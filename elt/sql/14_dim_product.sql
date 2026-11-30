-- ============================================================
-- 14_dim_product.sql | shop.products + categories + brands -> dw.dim_product
--
-- 雪花压平成星型：products 只存 category_id / brand_id，分析要多 join 两次，
-- agent 生成的 SQL 很容易漏 join 导致品类销售额错。压平后只留一层。
--
-- 用 LEFT JOIN 不用 INNER JOIN：品类或品牌缺失的商品也要留在维度里，
-- 否则事实表会出现找不到维度的孤儿行，join 后金额直接消失。
--
-- 商品扩展属性不在这里，见 dim_product_attr（竖表，属性类型可扩展）。
-- ============================================================

DELETE FROM dw.dim_product;

INSERT INTO dw.dim_product (product_id, product_name, category, brand, list_price)
SELECT p.product_id,
       p.product_name,
       c.category_name,
       b.brand_name,
       p.list_price
FROM shop.products p
         LEFT JOIN shop.categories c ON c.category_id = p.category_id
         LEFT JOIN shop.brands b ON b.brand_id = p.brand_id
WHERE p.is_deleted = 0;
