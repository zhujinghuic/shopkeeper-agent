-- ============================================================
-- 21_dim_campaign.sql | shop.campaigns -> dw.dim_campaign
--
-- description 是运营长文本，不进数仓（会污染向量检索，分析也用不上）。
-- 活动挂了哪些券见 dim_campaign_coupon，哪些商家参加见 dim_merchant_campaign。
-- ============================================================

DELETE FROM dw.dim_campaign;

INSERT INTO dw.dim_campaign (campaign_id, campaign_title, campaign_type,
                             start_date, end_date, status, budget)
SELECT campaign_id, campaign_title, campaign_type,
       start_date, end_date, status, budget
FROM shop.campaigns;
