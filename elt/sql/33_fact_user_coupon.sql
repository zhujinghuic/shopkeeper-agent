-- ============================================================
-- 33_fact_user_coupon.sql | shop.user_coupons -> dw.fact_user_coupon
--
-- 粒度：一行一张用户券，包含已领取但没用掉的券。
-- 如果只用 order_coupons（核销记录）建事实，核销率的分母就没了 ——
-- 所以这里以 user_coupons 为准，order_id / used_time 就是核销结果。
--
-- used_flag 是派生列：coupon_status = 20（已使用）记 1。
-- 求和得核销张数，求平均得核销率，比让 agent 写 CASE WHEN 更稳。
-- ============================================================

DELETE FROM dw.fact_user_coupon;

INSERT INTO dw.fact_user_coupon (user_coupon_id, coupon_id, customer_id, campaign_id,
                                 order_id, date_id, coupon_status, used_flag, discount_amount)
SELECT u.user_coupon_id,
       u.coupon_id,
       u.customer_id,
       u.campaign_id,
       u.order_id,
       CAST(DATE_FORMAT(u.receive_time, '%Y%m%d') AS UNSIGNED) AS date_id,
       u.status,
       CASE WHEN u.status = 20 THEN 1 ELSE 0 END               AS used_flag,
       COALESCE(u.discount_amount, 0)                          AS discount_amount
FROM shop.user_coupons u;
