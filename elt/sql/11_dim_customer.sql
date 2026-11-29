-- ============================================================
-- 11_dim_customer.sql | shop.customers -> dw.dim_customer
--
-- 过滤软删除：customers 有 is_deleted 标记，逻辑删除的客户不该进维度。
-- dw 只保留分析需要的描述性属性，phone / email / created_at 属于隐私或
-- 事务字段，不进维度表。
-- ============================================================

DELETE FROM dw.dim_customer;

INSERT INTO dw.dim_customer (customer_id, customer_name, gender, member_level)
SELECT customer_id,
       customer_name,
       gender,
       member_level
FROM shop.customers
WHERE is_deleted = 0;
