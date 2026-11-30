-- ============================================================
-- 12_dim_customer.sql | shop.customers -> dw.dim_customer
--
-- 过滤软删除：逻辑删除的客户不该进维度。
-- phone / email 属敏感字段，按用户要求仍入库，可见性交给查询权限控制。
-- created_at / updated_at 是事务字段，分析用不上，不进维度。
-- ============================================================

DELETE FROM dw.dim_customer;

INSERT INTO dw.dim_customer (customer_id, customer_name, gender, member_level, phone, email)
SELECT customer_id, customer_name, gender, member_level, phone, email
FROM shop.customers
WHERE is_deleted = 0;
