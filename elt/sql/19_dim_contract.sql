-- ============================================================
-- 19_dim_contract.sql | shop.contracts -> dw.dim_contract
--
-- 合同进数仓是为了能查「某商家佣金率多少、合同什么时候到期」，
-- 结算口径本身仍由 fact_reconciliation 上的 commission_rate 快照承担，
-- 两边不一致时以对账事实为准（合同可能中途改过）。
-- ============================================================

DELETE FROM dw.dim_contract;

INSERT INTO dw.dim_contract (contract_id, contract_no, merchant_id, contract_name,
                             commission_rate, settlement_cycle, package_fee,
                             deposit_amount, start_date, end_date, status)
SELECT contract_id, contract_no, merchant_id, contract_name,
       commission_rate, settlement_cycle, package_fee,
       deposit_amount, start_date, end_date, status
FROM shop.contracts;
