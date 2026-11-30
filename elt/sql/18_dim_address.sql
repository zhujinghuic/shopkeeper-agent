-- ============================================================
-- 18_dim_address.sql | shop.addresses -> dw.dim_address
--
-- 收货地址明细：详细地址属敏感字段，入库后按查询权限控制。
-- 注意事实表里的 region_id 用的是下单时的收货地区快照（orders.region_id），
-- 不是这里 join 出来的当前默认地址，避免客户改地址后历史订单归属漂移。
-- ============================================================

DELETE FROM dw.dim_address;

INSERT INTO dw.dim_address (address_id, customer_id, region_id, detail, is_default)
SELECT address_id, customer_id, region_id, detail, is_default
FROM shop.addresses;
