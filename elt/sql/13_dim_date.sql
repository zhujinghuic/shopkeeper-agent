-- ============================================================
-- 13_dim_date.sql | shop.orders -> dw.dim_date
--
-- 日期维度没有源表，是从订单日期派生出来的。
-- 不从 2025-01-01 硬编码生成 365 行：那种写法在订单跨年后就缺日期了。
-- 这里按订单里真实出现过的日期 DISTINCT 出来，数据驱动，永远不会漏。
--
-- date_id 用 yyyyMMdd 的整数（20250101），配合 fact_order.date_id 做整型关联，
-- 比字符串日期快，也是数仓里最常见的日期键约定。
-- ============================================================

DELETE FROM dw.dim_date;

INSERT INTO dw.dim_date (date_id, year, quarter, month, day)
SELECT DISTINCT CAST(DATE_FORMAT(order_date, '%Y%m%d') AS UNSIGNED) AS date_id,
                YEAR(order_date)                                  AS year,
                CONCAT('Q', QUARTER(order_date))                  AS quarter,
                MONTH(order_date)                                 AS month,
                DAY(order_date)                                   AS day
FROM shop.orders
WHERE order_date IS NOT NULL;
