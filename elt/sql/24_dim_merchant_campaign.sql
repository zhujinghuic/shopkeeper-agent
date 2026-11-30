-- ============================================================
-- 24_dim_merchant_campaign.sql | shop.merchant_campaigns -> dw.dim_merchant_campaign
--
-- 桥接表：商家报名参加活动，多对多。
-- status 表示报名审核状态：10 待审核 / 20 已通过 / 30 已拒绝。
-- ============================================================

DELETE FROM dw.dim_merchant_campaign;

INSERT INTO dw.dim_merchant_campaign (merchant_campaign_id, merchant_id, campaign_id, join_time, status)
SELECT merchant_campaign_id, merchant_id, campaign_id, join_time, status
FROM shop.merchant_campaigns;
