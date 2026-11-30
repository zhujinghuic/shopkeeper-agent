-- ============================================================
-- 16_dim_shop.sql | shop.shops -> dw.dim_shop
--
-- 不冗余商家名称：merchant_name 只在 dim_merchant 存一份。
-- 两处同名会让 agent 在不同表间随机选，选错就 join 错对象。
-- 需要商家名时 join dim_merchant。
-- ============================================================

DELETE FROM dw.dim_shop;

INSERT INTO dw.dim_shop (shop_id, shop_name, merchant_id, region_id,
                         shop_level, shop_category, open_date, status)
SELECT shop_id, shop_name, merchant_id, region_id,
       shop_level, shop_category, open_date, status
FROM shop.shops;
