-- ============================================================
-- 10_dim_region.sql | shop.regions -> dw.dim_region
--
-- 源表本身就是标准维度，1:1 搬运，只挑 dw 需要的四个字段。
-- regions 没有 is_deleted，不用过滤。
-- DELETE + INSERT 是全量覆盖：保证 dw 和 shop 严格一致，
-- 源端删掉的行不会在 dw 里留残影。115 行的量不值得做增量。
-- ============================================================

DELETE FROM dw.dim_region;

INSERT INTO dw.dim_region (region_id, province, region_name, country)
SELECT region_id,
       province,
       region_name,
       country
FROM shop.regions;
