-- ============================================================
-- 23_dim_campaign_coupon.sql | shop.campaign_coupons -> dw.dim_campaign_coupon
--
-- 桥接表 + 库存：一行一个「活动挂一张券」的投放配置。
-- stock / remain_stock 是投放量和剩余库存，用于活动券投放与核销率分析。
-- ============================================================

DELETE FROM dw.dim_campaign_coupon;

INSERT INTO dw.dim_campaign_coupon (campaign_coupon_id, campaign_id, coupon_id, stock, remain_stock)
SELECT campaign_coupon_id, campaign_id, coupon_id, stock, remain_stock
FROM shop.campaign_coupons;
