-- ============================================================
-- 10_dim_date.sql | shop.orders -> dw.dim_date
--
-- 日期维度没有源表，从订单时间派生。
-- 不硬编码 2025-01-01 起 365 行：订单跨年后就会缺日期。
-- 按真实出现过的日期 DISTINCT，数据驱动，永远不会漏。
--
-- date_id 用 yyyyMMdd 整数（20250101），配合事实表的 date_id 做整型关联。
-- ============================================================

DELETE FROM dw.dim_date;

INSERT INTO dw.dim_date (date_id, year, quarter, month, day)
SELECT DISTINCT CAST(DATE_FORMAT(order_time, '%Y%m%d') AS UNSIGNED) AS date_id,
                YEAR(order_time)                                  AS year,
                CONCAT('Q', QUARTER(order_time))                   AS quarter,
                MONTH(order_time)                                 AS month,
                DAY(order_time)                                   AS day
FROM shop.orders
WHERE order_time IS NOT NULL;
