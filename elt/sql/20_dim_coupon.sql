-- ============================================================
-- 20_dim_coupon.sql | shop.coupons -> dw.dim_coupon
--
-- coupon_type / discount_type 是「类型」，不是状态，保留字符串；
-- status 是状态，已改成 tinyint（10 启用 / 20 停用）。
-- 券和活动的多对多关系不在这里，见 dim_campaign_coupon。
-- ============================================================

DELETE FROM dw.dim_coupon;

INSERT INTO dw.dim_coupon (coupon_id, coupon_name, coupon_type, discount_type,
                           face_value, discount_rate, threshold_amount, per_user_limit,
                           status, valid_from, valid_to)
SELECT coupon_id, coupon_name, coupon_type, discount_type,
       face_value, discount_rate, threshold_amount, per_user_limit,
       status, valid_from, valid_to
FROM shop.coupons;
