-- ============================================================
-- 20_fact_order.sql | shop.orders + order_items -> dw.fact_order
--
-- 粒度：一个 (order_id, product_id)，也就是「订单行」。
-- 不要用 order_id 单列做主键 —— 一单多品时会互相覆盖，GMV 直接漏行。
--
-- 转换做了四件事：
--   1. orders 和 order_items 打平成一行一商品
--   2. order_date 转成 date_id 整数，和 dim_date 对齐
--   3. quantity / amount 按 (订单, 商品) SUM，兼容同一商品多行明细
--   4. 过滤两侧的 is_deleted 软删除
--
-- region_id 取 orders 上的冗余值（下单时的收货区域快照）。
-- 如果哪天 orders.region_id 允许为空，改成 COALESCE(o.region_id, a.region_id)
-- 再 LEFT JOIN shop.addresses a ON a.customer_id = o.customer_id AND a.is_default = 1。
--
-- 这里不做 order_status 过滤，全量订单都进事实表。
-- 将来要只算有效订单，在 WHERE 加条件，或在 fact 里加 status 列由查询侧过滤，
-- 不要在这一层偷偷过滤 —— 会让「订单总数」和「GMV」的口径对不上。
-- ============================================================

DELETE FROM dw.fact_order;

INSERT INTO dw.fact_order (order_id, customer_id, product_id, date_id, region_id,
                           order_quantity, order_amount)
SELECT o.order_id,
       o.customer_id,
       oi.product_id,
       CAST(DATE_FORMAT(o.order_date, '%Y%m%d') AS UNSIGNED) AS date_id,
       o.region_id,
       SUM(oi.quantity)                                      AS order_quantity,
       SUM(oi.amount)                                        AS order_amount
FROM shop.orders o
         JOIN shop.order_items oi
              ON oi.order_id = o.order_id
                  AND oi.is_deleted = 0
WHERE o.is_deleted = 0
GROUP BY o.order_id,
         o.customer_id,
         oi.product_id,
         o.order_date,
         o.region_id;
