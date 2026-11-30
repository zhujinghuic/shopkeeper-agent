-- ============================================================
-- 22_dim_customer_segment.sql | shop.segment_customers -> dw.dim_customer_segment
--
-- 桥接表：一个客户可属于多个人群，一个群也有多个客户。
-- 按人群统计客户数必须 count(distinct customer_id)，否则跨群的人会重复计。
-- ============================================================

DELETE FROM dw.dim_customer_segment;

INSERT INTO dw.dim_customer_segment (customer_id, segment_id, join_time)
SELECT customer_id, segment_id, join_time
FROM shop.segment_customers;
