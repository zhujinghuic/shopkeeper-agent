-- ============================================================
-- 32_fact_refund.sql | shop.order_refunds + orders -> dw.fact_refund
--
-- 粒度：一行一笔退款单。业务已简化为「一单最多退一次、且整单退」，
-- 所以 refund_amount 正常应等于订单实付，靠 shop 侧
-- uk_refunds_order 唯一索引 + 数据校验保证。
--
-- 客户 / 店铺 / 商家三个维度从 orders 带过来：退款表本身只有 order_id，
-- 不冗余存这三列，join 一次比让业务表存三份快照更可靠。
--
-- date_id 取申请日期：退款分析通常看「什么时候申请的」，
-- 打款时间（finish_time）留在业务库，不重复建列。
-- ============================================================

DELETE FROM dw.fact_refund;

INSERT INTO dw.fact_refund (refund_id, order_id, customer_id, shop_id, merchant_id,
                            date_id, refund_type, refund_status, refund_reason, refund_amount)
SELECT r.refund_id,
       r.order_id,
       o.customer_id,
       o.shop_id,
       o.merchant_id,
       CAST(DATE_FORMAT(r.apply_time, '%Y%m%d') AS UNSIGNED) AS date_id,
       r.refund_type,
       r.refund_status,
       r.refund_reason,
       r.refund_amount
FROM shop.order_refunds r
         JOIN shop.orders o ON o.order_id = r.order_id;
