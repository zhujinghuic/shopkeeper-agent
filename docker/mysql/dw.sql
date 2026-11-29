SET NAMES utf8mb4;

CREATE DATABASE IF NOT EXISTS dw DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
GRANT ALL PRIVILEGES ON dw.* TO 'didilili'@'%';
USE dw;

-- ============================================================
-- dw 只建结构，不写任何 INSERT。
-- 数据一律由 elt/run_etl.py 从 shop 库同步生成：
--     python -m elt.run_etl
-- 手工往 dw 里补数据，会让「dw 和 shop 严格一致」这个前提失效，
-- 后面 agent 算出来的数和业务库对不上时也无从排查。
-- ============================================================


DROP TABLE IF EXISTS dim_region;
CREATE TABLE dim_region
(
    region_id   VARCHAR(20) PRIMARY KEY,
    province    VARCHAR(50),
    region_name VARCHAR(50),
    country     VARCHAR(50)
);


DROP TABLE IF EXISTS dim_customer;
CREATE TABLE dim_customer
(
    customer_id   VARCHAR(20) PRIMARY KEY,
    customer_name VARCHAR(50),
    gender        VARCHAR(10),
    member_level  VARCHAR(20)
);


DROP TABLE IF EXISTS dim_product;
CREATE TABLE dim_product
(
    product_id   VARCHAR(20) PRIMARY KEY,
    product_name VARCHAR(200),
    category     VARCHAR(50),
    brand        VARCHAR(50)
);


DROP TABLE IF EXISTS dim_date;
CREATE TABLE dim_date
(
    date_id INT PRIMARY KEY,
    year    INT,
    quarter VARCHAR(2),
    month   INT,
    day     INT
);


-- 粒度是一个 (order_id, product_id)，也就是订单行。
-- 不能用 order_id 单列做主键：一单多品时多行会互相覆盖，GMV 会漏。
DROP TABLE IF EXISTS fact_order;
CREATE TABLE fact_order
(
    order_id       VARCHAR(30),
    customer_id    VARCHAR(20),
    product_id     VARCHAR(20),
    date_id        INT,
    region_id      VARCHAR(20),
    order_quantity INT,
    order_amount   FLOAT,
    PRIMARY KEY (order_id, product_id)
);
