-- ============================================================
-- 34_fact_reconciliation.sql | shop.reconciliations -> dw.fact_reconciliation
--
-- 粒度：一个商家店铺一个对账周期一行。
--
-- period_start / period_end 是账期区间，不进数仓：
-- 统计一律按 date_id（对账日期）聚合，避免一个月跨两个维度键时重复计数。
-- 真要查账期，回 shop 库看原表。
--
-- 费用构成（佣金/货款/包装费/退款）不在本表，见 fact_reconciliation_detail。
-- ============================================================

DELETE FROM dw.fact_reconciliation;

INSERT INTO dw.fact_reconciliation (recon_id, merchant_id, shop_id, date_id,
                                    order_count, gmv, refund_amount, package_fee,
                                    subsidy_amount, commission_rate, platform_income,
                                    merchant_income, gross_profit, settle_amount, status)
SELECT recon_id,
       merchant_id,
       shop_id,
       CAST(DATE_FORMAT(recon_date, '%Y%m%d') AS UNSIGNED) AS date_id,
       order_count,
       gmv,
       refund_amount,
       package_fee,
       subsidy_amount,
       commission_rate,
       platform_income,
       merchant_income,
       gross_profit,
       settle_amount,
       status
FROM shop.reconciliations;
