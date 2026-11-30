-- ============================================================
-- 35_fact_reconciliation_detail.sql | shop.reconciliation_details -> dw.fact_reconciliation_detail
--
-- 粒度：一行一个费用项（COMMISSION 佣金 / GOODS 货款 / PACKAGE 包装费 / REFUND 退款）。
-- 保留明细是为了能回答「这张账单里佣金扣了多少、退款抵了多少」，
-- 汇总后应与 fact_reconciliation 的对应列一致，不一致就说明对账口径有 bug。
-- ============================================================

DELETE FROM dw.fact_reconciliation_detail;

INSERT INTO dw.fact_reconciliation_detail (detail_id, recon_id, fee_type, amount, remark)
SELECT detail_id, recon_id, fee_type, amount, remark
FROM shop.reconciliation_details;
