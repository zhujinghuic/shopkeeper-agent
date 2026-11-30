-- ============================================================
-- 31_fact_order_pay.sql | shop.orders + payments -> dw.fact_order_pay
--
-- 粒度：一行一个订单，只存订单级金额与支付方式。
-- 与 fact_order 用同一套过滤条件（成交且未退款），保证两张表的订单集合一致，
-- 否则「订单数」和「GMV」两个指标从不同表取，口径会对不上。
--
-- payments 与 orders 是一对一（shop 侧有 uk_payments_order 唯一索引保证），
-- 所以 LEFT JOIN 不会放大行数；理论上还能用 orders.pay_time 反查，
-- 这里显式 join 是为了把支付方式带出来。
-- ============================================================

DELETE FROM dw.fact_order_pay;

INSERT INTO dw.fact_order_pay (order_id, customer_id, date_id, region_id, shop_id,
                               merchant_id, pay_method, order_status,
                               goods_amount, discount_amount, package_fee, pay_amount)
SELECT o.order_id,
       o.customer_id,
       CAST(DATE_FORMAT(o.order_time, '%Y%m%d') AS UNSIGNED) AS date_id,
       o.region_id,
       o.shop_id,
       o.merchant_id,
       p.pay_method,
       o.order_status,
       o.goods_amount,
       o.discount_amount,
       o.package_fee,
       o.pay_amount
FROM shop.orders o
         LEFT JOIN shop.payments p ON p.order_id = o.order_id
WHERE o.is_deleted = 0
  AND o.order_status >= 20
  AND o.refund_status = 10;
