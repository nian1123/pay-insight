from dataclasses import dataclass

from sqlglot import exp, parse


@dataclass
class SQLGuardResult:
    allowed: bool
    reason: str
    rewritten_sql: str | None = None


class SQLGuardService:
    def __init__(self) -> None:
        self.allowed_tables = {
            "fact_transactions",
            "fact_refunds",
            "fact_chargebacks",
            "dim_merchants",
            "dim_channels",
            "dim_error_codes",
        }
        self.l3_columns = {"profit", "net_profit", "partner_share", "channel_cost"}
        self.l2_columns = {"user_id", "phone", "card_no", "device_id"}

    def guard(self, level: str, sql: str) -> SQLGuardResult:
        if sql.count(";") > 1:
            return SQLGuardResult(False, "仅允许单条 SELECT 语句。")
        try:
            statements = parse(sql, read="clickhouse")
        except Exception:
            return SQLGuardResult(False, "SQL 语法错误，无法解析。")
        if len(statements) != 1:
            return SQLGuardResult(False, "仅允许单条 SQL。")

        statement = statements[0]
        if not isinstance(statement, exp.Select):
            return SQLGuardResult(False, "仅允许 SELECT 查询。")
        if any(
            any(True for _ in statement.find_all(forbidden))
            for forbidden in (exp.Insert, exp.Update, exp.Delete, exp.Create)
        ):
            return SQLGuardResult(False, "不允许写操作或 DDL。")
        if any(True for _ in statement.find_all(exp.Star)):
            return SQLGuardResult(False, "不允许 SELECT *，请显式列出字段。")

        table_names = {t.name for t in statement.find_all(exp.Table) if t.name}
        if not table_names.issubset(self.allowed_tables):
            return SQLGuardResult(False, "访问了未授权的数据表。")

        column_names = {c.name.lower() for c in statement.find_all(exp.Column) if c.name}
        if level in {"low", "mid"} and (column_names & self.l3_columns):
            return SQLGuardResult(False, "当前权限不允许查询 L3a/L3b 字段。")
        if level == "low" and (column_names & self.l2_columns):
            return SQLGuardResult(False, "当前低权限不允许查询明细敏感字段。")

        if statement.args.get("limit") is None:
            statement = statement.limit(200)
        rewritten = statement.sql(dialect="clickhouse")
        return SQLGuardResult(True, "allowed", rewritten_sql=rewritten)


sql_guard_service = SQLGuardService()
