-- ============================================================
-- 11_dim_region.sql | shop.regions -> dw.dim_region
-- 地区维度没有层级依赖，直接搬运。
-- ============================================================

DELETE FROM dw.dim_region;

INSERT INTO dw.dim_region (region_id, province, region_name, country)
SELECT region_id, province, region_name, country
FROM shop.regions;
