-- ============================================================
-- 30_fact_order.sql | shop.orders + order_items -> dw.fact_order
--
-- 粒度：一个 (order_id, product_id)，也就是「订单行」。
-- 不能用 order_id 单列做主键 —— 一单多品时会互相覆盖，GMV 直接漏行。
--
-- 口径（按业务要求简化）：
--   1. 只取已成交订单：order_status >= 20（PAID 20 / SIGNED 30 / COMPLETED 40）
--   2. 且未发生退款：refund_status = 10
--   这样任何金额指标直接 SUM 就落在本表上，不需要再带状态条件，
--   退款订单单独在 fact_refund 里，不会重复计入 GMV。
--
-- 订单级金额（优惠 / 运费 / 实付）不在本表，见 fact_order_pay：
-- 放在行粒度上，一单多品会重复计数。
-- ============================================================

DELETE FROM dw.fact_order;

INSERT INTO dw.fact_order (order_id, product_id, customer_id, date_id, region_id,
                           shop_id, merchant_id, order_status, order_quantity, order_amount)
SELECT o.order_id,
       oi.product_id,
       o.customer_id,
       CAST(DATE_FORMAT(o.order_time, '%Y%m%d') AS UNSIGNED) AS date_id,
       o.region_id,
       o.shop_id,
       o.merchant_id,
       o.order_status,
       SUM(oi.quantity)                                      AS order_quantity,
       SUM(oi.amount)                                        AS order_amount
FROM shop.orders o
         JOIN shop.order_items oi
              ON oi.order_id = o.order_id
                  AND oi.is_deleted = 0
WHERE o.is_deleted = 0
  AND o.order_status >= 20
  AND o.refund_status = 10
GROUP BY o.order_id,
         oi.product_id,
         o.customer_id,
         o.order_time,
         o.region_id,
         o.shop_id,
         o.merchant_id,
         o.order_status;
