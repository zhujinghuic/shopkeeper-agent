-- ============================================================
-- 15_dim_product_attr.sql | shop.product_attributes -> dw.dim_product_attr
--
-- 属性用竖表而不是宽表：现在的属性是颜色/尺码/规格/容量/口味，
-- 明天加「材质」「适用季节」时，宽表要 ALTER 加列、改 ETL、改元数据，
-- 竖表一行新数据就够，业务扩展不需要动结构。
--
-- 查询代价是必须按 attr_name 过滤后再 join，例如：
--     join dw.dim_product_attr a on a.product_id = p.product_id and a.attr_name = '颜色'
--
-- sort_no 是业务展示排序，分析用不上，不搬。
-- ============================================================

DELETE FROM dw.dim_product_attr;

INSERT INTO dw.dim_product_attr (attr_id, product_id, attr_name, attr_value)
SELECT pa.attr_id,
       pa.product_id,
       pa.attr_name,
       pa.attr_value
FROM shop.product_attributes pa
         JOIN shop.products p ON p.product_id = pa.product_id AND p.is_deleted = 0;
