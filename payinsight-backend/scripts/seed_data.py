"""
向 ClickHouse 写入模拟支付交易数据，用于 Chat BI 演示。

用法:
    python scripts/seed_data.py

会创建 fact_transactions 表（如不存在）并插入约 10000 条近 30 天的交易记录。
"""

import random
import uuid
from datetime import datetime, timedelta, timezone

import httpx

CH_HOST = "localhost"
CH_PORT = 8123
CH_DB = "default"
CH_USER = "default"
CH_PASSWORD = "payinsight"

NUM_ROWS = 10000
DAYS_BACK = 30

MERCHANTS = [
    ("M1001", "星巴克旗舰店"),
    ("M1002", "瑞幸咖啡"),
    ("M1003", "盒马鲜生"),
    ("M1004", "美团外卖"),
    ("M1005", "滴滴出行"),
    ("M1006", "京东商城"),
    ("M1007", "淘宝天猫"),
    ("M1008", "拼多多"),
    ("M1009", "网易严选"),
    ("M1010", "小米商城"),
]

CHANNELS = [
    ("ALIPAY", 0.97),
    ("WECHAT", 0.96),
    ("UNIONPAY", 0.93),
    ("VISA", 0.91),
    ("MASTERCARD", 0.90),
    ("JD_PAY", 0.94),
    ("APPLE_PAY", 0.95),
]

ERROR_CODES = [
    "E1001_TIMEOUT",
    "E1002_INSUFFICIENT_BALANCE",
    "E1003_RISK_REJECTED",
    "E1004_CHANNEL_UNAVAILABLE",
    "E1005_DUPLICATE_ORDER",
    "E1006_INVALID_CARD",
    "E1007_LIMIT_EXCEEDED",
]

CURRENCIES = ["CNY"]

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS fact_transactions (
    transaction_id String,
    order_id String,
    merchant_id String,
    merchant_name String,
    channel_code String,
    amount Decimal64(2),
    currency String DEFAULT 'CNY',
    status Enum8('success' = 1, 'failed' = 2, 'pending' = 3, 'refunded' = 4),
    error_code Nullable(String),
    tx_create_time DateTime,
    tx_finish_time Nullable(DateTime),
    refund_amount Decimal64(2) DEFAULT 0,
    user_id String,
    device_type Enum8('ios' = 1, 'android' = 2, 'web' = 3, 'mini_program' = 4),
    city String
) ENGINE = MergeTree()
ORDER BY (tx_create_time, merchant_id, channel_code)
PARTITION BY toYYYYMM(tx_create_time);
"""

CITIES = ["北京", "上海", "广州", "深圳", "杭州", "成都", "武汉", "南京", "重庆", "苏州", "西安", "天津"]
DEVICES = ["ios", "android", "web", "mini_program"]


def generate_rows(n: int) -> list[str]:
    now = datetime.now(timezone.utc)
    rows = []

    for _ in range(n):
        merchant_id, merchant_name = random.choice(MERCHANTS)
        channel_code, base_success_rate = random.choice(CHANNELS)

        offset_seconds = random.randint(0, DAYS_BACK * 86400)
        tx_time = now - timedelta(seconds=offset_seconds)

        hour = tx_time.hour
        if 10 <= hour <= 14 or 18 <= hour <= 22:
            amount = round(random.uniform(5, 2000), 2)
        else:
            amount = round(random.uniform(1, 500), 2)

        day_of_week = tx_time.weekday()
        success_rate = base_success_rate
        if day_of_week >= 5:
            success_rate -= 0.02
        if 0 <= hour <= 5:
            success_rate -= 0.03

        rand = random.random()
        if rand < success_rate:
            status = "success"
            error_code = "\\N"
            finish_offset = random.randint(1, 30)
            finish_time = tx_time + timedelta(seconds=finish_offset)

            if random.random() < 0.03:
                status = "refunded"
                refund_amount = round(amount * random.uniform(0.5, 1.0), 2)
            else:
                refund_amount = 0
        elif rand < success_rate + 0.02:
            status = "pending"
            error_code = "\\N"
            finish_time = None
            refund_amount = 0
        else:
            status = "failed"
            error_code = random.choice(ERROR_CODES)
            finish_time = tx_time + timedelta(seconds=random.randint(1, 5))
            refund_amount = 0

        tx_id = str(uuid.uuid4()).replace("-", "")[:20]
        order_id = f"ORD{tx_time.strftime('%Y%m%d')}{random.randint(100000, 999999)}"
        user_id = f"U{random.randint(10000, 99999)}"
        device = random.choice(DEVICES)
        city = random.choice(CITIES)

        finish_str = finish_time.strftime("%Y-%m-%d %H:%M:%S") if finish_time else "\\N"
        tx_time_str = tx_time.strftime("%Y-%m-%d %H:%M:%S")

        row = "\t".join([
            tx_id,
            order_id,
            merchant_id,
            merchant_name,
            channel_code,
            str(amount),
            "CNY",
            status,
            error_code,
            tx_time_str,
            finish_str,
            str(refund_amount),
            user_id,
            device,
            city,
        ])
        rows.append(row)

    return rows


def main() -> None:
    base_url = f"http://{CH_HOST}:{CH_PORT}/"
    auth = (CH_USER, CH_PASSWORD)

    print("Creating table fact_transactions ...")
    with httpx.Client(timeout=30) as client:
        resp = client.post(
            base_url,
            params={"query": CREATE_TABLE_SQL, "database": CH_DB},
            auth=auth,
        )
        resp.raise_for_status()
        print("  Table ready.")

        count_resp = client.post(
            base_url,
            params={"query": "SELECT count() FROM fact_transactions", "database": CH_DB},
            auth=auth,
        )
        existing = int(count_resp.text.strip())
        if existing > 0:
            print(f"  Table already has {existing} rows. Truncating ...")
            client.post(
                base_url,
                params={"query": "TRUNCATE TABLE fact_transactions", "database": CH_DB},
                auth=auth,
            )

        print(f"Generating {NUM_ROWS} rows ...")
        rows = generate_rows(NUM_ROWS)

        batch_size = 2000
        for i in range(0, len(rows), batch_size):
            batch = rows[i:i + batch_size]
            data = "\n".join(batch)
            resp = client.post(
                base_url,
                params={
                    "query": "INSERT INTO fact_transactions FORMAT TabSeparated",
                    "database": CH_DB,
                },
                content=data.encode("utf-8"),
                auth=auth,
            )
            resp.raise_for_status()
            print(f"  Inserted {min(i + batch_size, len(rows))}/{len(rows)} rows")

        final_count = client.post(
            base_url,
            params={"query": "SELECT count() FROM fact_transactions", "database": CH_DB},
            auth=auth,
        )
        print(f"\nDone! Total rows in fact_transactions: {final_count.text.strip()}")

        print("\nSample queries:")
        for label, sql in [
            ("状态分布", "SELECT status, count() AS cnt FROM fact_transactions GROUP BY status ORDER BY cnt DESC"),
            ("通道成功率", "SELECT channel_code, countIf(status='success')/count() AS rate, count() AS total FROM fact_transactions GROUP BY channel_code ORDER BY rate DESC"),
            ("TOP5 商户交易额", "SELECT merchant_name, sum(amount) AS total_amount FROM fact_transactions GROUP BY merchant_name ORDER BY total_amount DESC LIMIT 5"),
            ("近7天日交易量", "SELECT toDate(tx_create_time) AS dt, count() AS cnt FROM fact_transactions WHERE tx_create_time >= now() - INTERVAL 7 DAY GROUP BY dt ORDER BY dt"),
        ]:
            resp = client.post(
                base_url,
                params={"query": sql + " FORMAT PrettyCompact", "database": CH_DB},
                auth=auth,
            )
            print(f"\n-- {label}")
            print(resp.text)


if __name__ == "__main__":
    main()
