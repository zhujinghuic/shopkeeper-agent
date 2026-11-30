-- ============================================================
-- 17_dim_merchant.sql | shop.merchants -> dw.dim_merchant
--
-- 证照编号与到期日属敏感字段，按要求入库，可见性交给查询权限控制。
-- contact_name / contact_phone 是联系人信息，分析场景用不到，不搬。
-- ============================================================

DELETE FROM dw.dim_merchant;

INSERT INTO dw.dim_merchant (merchant_id, merchant_name, qualification_type,
                             qualification_no, qualification_expire_date,
                             registered_capital, status)
SELECT merchant_id, merchant_name, qualification_type,
       qualification_no, qualification_expire_date,
       registered_capital, status
FROM shop.merchants
WHERE is_deleted = 0;
