-- ============================================================
-- 13_dim_segment.sql | shop.customer_segments -> dw.dim_segment
-- 人群（客群）维度，客户与人群的归属走桥接表 dim_customer_segment。
-- ============================================================

DELETE FROM dw.dim_segment;

INSERT INTO dw.dim_segment (segment_id, segment_name, rule_desc, status)
SELECT segment_id, segment_name, rule_desc, status
FROM shop.customer_segments;
