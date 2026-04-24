cube(`transactions`, {
  sql: `SELECT * FROM fact_transactions`,

  measures: {
    count: {
      type: `count`,
    },
    successCount: {
      sql: `status`,
      type: `count`,
      filters: [{ sql: `${CUBE}.status = 'success'` }],
    },
    successRate: {
      sql: `CASE WHEN {count} = 0 THEN 0 ELSE {successCount} * 1.0 / {count} END`,
      type: `number`,
      format: `percent`,
    },
    totalAmount: {
      sql: `amount`,
      type: `sum`,
    },
  },

  dimensions: {
    merchantId: {
      sql: `merchant_id`,
      type: `string`,
    },
    channelCode: {
      sql: `channel_code`,
      type: `string`,
    },
    status: {
      sql: `status`,
      type: `string`,
    },
    createdAt: {
      sql: `tx_create_time`,
      type: `time`,
    },
  },
});
