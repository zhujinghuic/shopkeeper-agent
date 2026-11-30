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
--
-- 建模约定：
--   1. 维度表存描述性属性，事实表存可度量的数值 + 维度外键
--   2. 桥接表只解决多对多（客户-人群、活动-券、商家-活动）
--   3. 订单级金额放 fact_order_pay，不放 fact_order，否则一单多品会重复计数
--   4. 状态列全为 tinyint，码值含义见字段 COMMENT
--   5. 事实表只含「成交且未退款」的订单（order_status >= 20 且 refund_status = 10）
-- ============================================================


-- ============================================================
-- 维度
-- ============================================================

DROP TABLE IF EXISTS dim_date;
CREATE TABLE dim_date
(
    date_id INT PRIMARY KEY COMMENT '日期键 yyyyMMdd',
    year    INT COMMENT '年',
    quarter VARCHAR(2) COMMENT '季度 Q1-Q4',
    month   INT COMMENT '月',
    day     INT COMMENT '日'
);

DROP TABLE IF EXISTS dim_region;
CREATE TABLE dim_region
(
    region_id   VARCHAR(20) PRIMARY KEY COMMENT '地区ID',
    province    VARCHAR(50) COMMENT '省份',
    region_name VARCHAR(50) COMMENT '大区',
    country     VARCHAR(50) COMMENT '国家'
);

DROP TABLE IF EXISTS dim_customer;
CREATE TABLE dim_customer
(
    customer_id   VARCHAR(20) PRIMARY KEY COMMENT '客户ID',
    customer_name VARCHAR(50) COMMENT '客户名称',
    gender        VARCHAR(10) COMMENT '性别',
    member_level  VARCHAR(20) COMMENT '会员等级',
    phone         VARCHAR(20) COMMENT '手机号（敏感）',
    email         VARCHAR(100) COMMENT '邮箱（敏感）'
);

DROP TABLE IF EXISTS dim_segment;
CREATE TABLE dim_segment
(
    segment_id   VARCHAR(20) PRIMARY KEY COMMENT '人群ID',
    segment_name VARCHAR(50) COMMENT '人群名称',
    rule_desc    VARCHAR(300) COMMENT '圈选规则说明',
    status       TINYINT DEFAULT 10 COMMENT '10启用 20停用'
);

-- 桥接：客户与人群多对多
DROP TABLE IF EXISTS dim_customer_segment;
CREATE TABLE dim_customer_segment
(
    customer_id VARCHAR(20) NOT NULL COMMENT '客户ID',
    segment_id  VARCHAR(20) NOT NULL COMMENT '人群ID',
    join_time   DATETIME COMMENT '加入人群时间',
    PRIMARY KEY (customer_id, segment_id)
);

DROP TABLE IF EXISTS dim_product;
CREATE TABLE dim_product
(
    product_id   VARCHAR(20) PRIMARY KEY COMMENT '商品ID',
    product_name VARCHAR(200) COMMENT '商品名称',
    category     VARCHAR(50) COMMENT '品类',
    brand        VARCHAR(50) COMMENT '品牌',
    list_price   DECIMAL(10, 2) COMMENT '吊牌价'
);

-- 商品属性竖表，属性类型可扩展
DROP TABLE IF EXISTS dim_product_attr;
CREATE TABLE dim_product_attr
(
    attr_id     VARCHAR(40) PRIMARY KEY COMMENT '属性行ID',
    product_id  VARCHAR(20) COMMENT '商品ID',
    attr_name   VARCHAR(30) COMMENT '属性名',
    attr_value  VARCHAR(50) COMMENT '属性值',
    KEY idx_attr_product (product_id),
    KEY idx_attr_name (attr_name)
);

DROP TABLE IF EXISTS dim_shop;
CREATE TABLE dim_shop
(
    shop_id       VARCHAR(20) PRIMARY KEY COMMENT '店铺ID',
    shop_name     VARCHAR(100) COMMENT '店铺名称',
    merchant_id   VARCHAR(20) COMMENT '商家ID',
    region_id     VARCHAR(20) COMMENT '店铺所在地区ID',
    shop_level    VARCHAR(10) COMMENT '店铺等级 S/A/B/C',
    shop_category VARCHAR(30) COMMENT '店铺经营品类',
    open_date     DATE COMMENT '开业日期',
    status        TINYINT DEFAULT 10 COMMENT '10营业 20停业'
);

DROP TABLE IF EXISTS dim_merchant;
CREATE TABLE dim_merchant
(
    merchant_id              VARCHAR(20) PRIMARY KEY COMMENT '商家ID',
    merchant_name            VARCHAR(100) COMMENT '商家名称',
    qualification_type       VARCHAR(50) COMMENT '资质类型',
    qualification_no         VARCHAR(50) COMMENT '证照编号（敏感）',
    qualification_expire_date DATE COMMENT '证照到期日',
    registered_capital       DECIMAL(14, 2) COMMENT '注册资本',
    status                   TINYINT DEFAULT 10 COMMENT '10正常 20冻结'
);

DROP TABLE IF EXISTS dim_address;
CREATE TABLE dim_address
(
    address_id VARCHAR(20) PRIMARY KEY COMMENT '地址ID',
    customer_id VARCHAR(20) COMMENT '客户ID',
    region_id  VARCHAR(20) COMMENT '地区ID',
    detail     VARCHAR(200) COMMENT '详细地址（敏感）',
    is_default TINYINT(1) DEFAULT 0 COMMENT '是否默认地址'
);

DROP TABLE IF EXISTS dim_contract;
CREATE TABLE dim_contract
(
    contract_id       VARCHAR(20) PRIMARY KEY COMMENT '合同ID',
    contract_no       VARCHAR(40) COMMENT '合同编号',
    merchant_id       VARCHAR(20) COMMENT '商家ID',
    contract_name     VARCHAR(100) COMMENT '合同名称',
    commission_rate   DECIMAL(6, 4) COMMENT '佣金费率',
    settlement_cycle  VARCHAR(20) COMMENT '结算周期',
    package_fee       DECIMAL(10, 2) COMMENT '包装费标准',
    deposit_amount    DECIMAL(12, 2) COMMENT '保证金',
    start_date        DATE COMMENT '生效日期',
    end_date          DATE COMMENT '到期日期',
    status            TINYINT DEFAULT 10 COMMENT '10生效中 20已到期 30已终止'
);

DROP TABLE IF EXISTS dim_coupon;
CREATE TABLE dim_coupon
(
    coupon_id        VARCHAR(20) PRIMARY KEY COMMENT '券ID',
    coupon_name      VARCHAR(100) COMMENT '券名称',
    coupon_type      VARCHAR(20) COMMENT '券类型 NORMAL/CASH_COUPON/PHYSICAL_CARD',
    discount_type    VARCHAR(20) COMMENT '优惠方式 CASH满减 DISCOUNT折扣',
    face_value       DECIMAL(10, 2) COMMENT '面额',
    discount_rate    DECIMAL(5, 4) COMMENT '折扣率',
    threshold_amount DECIMAL(10, 2) COMMENT '使用门槛',
    per_user_limit   INT COMMENT '每人限领',
    status           TINYINT DEFAULT 10 COMMENT '10启用 20停用',
    valid_from       DATE COMMENT '生效日期',
    valid_to         DATE COMMENT '失效日期'
);

DROP TABLE IF EXISTS dim_campaign;
CREATE TABLE dim_campaign
(
    campaign_id    VARCHAR(20) PRIMARY KEY COMMENT '活动ID',
    campaign_title VARCHAR(100) COMMENT '活动名称',
    campaign_type  VARCHAR(20) COMMENT '活动类型 PLATFORM/NEW_CUSTOMER/AGGREGATE',
    start_date     DATE COMMENT '开始日期',
    end_date       DATE COMMENT '结束日期',
    status         TINYINT DEFAULT 10 COMMENT '10未开始 20进行中 30已结束',
    budget         DECIMAL(12, 2) COMMENT '活动预算'
);

-- 桥接：活动与券多对多，带投放库存
DROP TABLE IF EXISTS dim_campaign_coupon;
CREATE TABLE dim_campaign_coupon
(
    campaign_coupon_id VARCHAR(40) PRIMARY KEY COMMENT '活动券配置ID',
    campaign_id        VARCHAR(20) COMMENT '活动ID',
    coupon_id          VARCHAR(20) COMMENT '券ID',
    stock              INT COMMENT '投放总量',
    remain_stock       INT COMMENT '剩余库存'
);

-- 桥接：商家与活动多对多
DROP TABLE IF EXISTS dim_merchant_campaign;
CREATE TABLE dim_merchant_campaign
(
    merchant_campaign_id VARCHAR(40) PRIMARY KEY COMMENT '报名记录ID',
    merchant_id          VARCHAR(20) COMMENT '商家ID',
    campaign_id          VARCHAR(20) COMMENT '活动ID',
    join_time            DATETIME COMMENT '报名时间',
    status               TINYINT DEFAULT 10 COMMENT '10待审核 20已通过 30已拒绝'
);


-- ============================================================
-- 事实
-- ============================================================

-- 订单行粒度：一个 (order_id, product_id) 一行，存行金额与销量。
-- 只含成交且未退款的订单：order_status >= 20 且 refund_status = 10。
-- 订单级金额（优惠/运费/实付）不在这里，见 fact_order_pay。
DROP TABLE IF EXISTS fact_order;
CREATE TABLE fact_order
(
    order_id       VARCHAR(30) COMMENT '订单号',
    product_id     VARCHAR(20) COMMENT '商品ID',
    customer_id    VARCHAR(20) COMMENT '客户ID',
    date_id        INT COMMENT '下单日期键',
    region_id      VARCHAR(20) COMMENT '收货地区ID',
    shop_id        VARCHAR(20) COMMENT '店铺ID',
    merchant_id    VARCHAR(20) COMMENT '商家ID',
    order_status   TINYINT COMMENT '10待支付 20已支付 30已签收 40已完成',
    order_quantity INT COMMENT '购买数量',
    order_amount   DECIMAL(12, 2) COMMENT '行成交金额',
    PRIMARY KEY (order_id, product_id),
    KEY idx_fact_order_date (date_id),
    KEY idx_fact_order_product (product_id)
);

-- 订单粒度：一行一单，存订单级金额。
DROP TABLE IF EXISTS fact_order_pay;
CREATE TABLE fact_order_pay
(
    order_id        VARCHAR(30) PRIMARY KEY COMMENT '订单号',
    customer_id     VARCHAR(20) COMMENT '客户ID',
    date_id         INT COMMENT '下单日期键',
    region_id       VARCHAR(20) COMMENT '收货地区ID',
    shop_id         VARCHAR(20) COMMENT '店铺ID',
    merchant_id     VARCHAR(20) COMMENT '商家ID',
    pay_method      VARCHAR(20) COMMENT '支付方式',
    order_status    TINYINT COMMENT '10待支付 20已支付 30已签收 40已完成',
    goods_amount    DECIMAL(12, 2) COMMENT '商品金额',
    discount_amount DECIMAL(12, 2) COMMENT '优惠金额',
    package_fee     DECIMAL(12, 2) COMMENT '包装费',
    pay_amount      DECIMAL(12, 2) COMMENT '实付金额',
    KEY idx_fact_pay_date (date_id)
);

-- 退款单粒度：一单最多一条退款（唯一约束在 shop 侧保证）
DROP TABLE IF EXISTS fact_refund;
CREATE TABLE fact_refund
(
    refund_id     VARCHAR(40) PRIMARY KEY COMMENT '退款单ID',
    order_id      VARCHAR(30) COMMENT '原订单号',
    customer_id   VARCHAR(20) COMMENT '客户ID',
    shop_id       VARCHAR(20) COMMENT '店铺ID',
    merchant_id   VARCHAR(20) COMMENT '商家ID',
    date_id       INT COMMENT '退款申请日期键',
    refund_type   VARCHAR(20) COMMENT '退款类型 REFUND_ONLY/RETURN_REFUND',
    refund_status TINYINT COMMENT '10处理中 20已退款 30已拒绝',
    refund_reason VARCHAR(100) COMMENT '退款原因',
    refund_amount DECIMAL(12, 2) COMMENT '退款金额',
    KEY idx_fact_refund_order (order_id),
    KEY idx_fact_refund_date (date_id)
);

-- 用户券粒度：一行一张券，含未核销
DROP TABLE IF EXISTS fact_user_coupon;
CREATE TABLE fact_user_coupon
(
    user_coupon_id  VARCHAR(40) PRIMARY KEY COMMENT '用户券ID',
    coupon_id       VARCHAR(20) COMMENT '券ID',
    customer_id     VARCHAR(20) COMMENT '客户ID',
    campaign_id     VARCHAR(20) COMMENT '活动ID',
    order_id        VARCHAR(30) COMMENT '核销订单号，未使用为空',
    date_id         INT COMMENT '领取日期键',
    coupon_status   TINYINT COMMENT '10已领取 20已使用 30已过期 40已退回',
    used_flag       TINYINT COMMENT '是否核销 0否 1是',
    discount_amount DECIMAL(10, 2) COMMENT '实际抵扣金额',
    KEY idx_fact_coupon_coupon (coupon_id),
    KEY idx_fact_coupon_customer (customer_id),
    KEY idx_fact_coupon_date (date_id)
);

-- 对账单粒度：一个商家店铺一个周期一行
DROP TABLE IF EXISTS fact_reconciliation;
CREATE TABLE fact_reconciliation
(
    recon_id        VARCHAR(40) PRIMARY KEY COMMENT '对账单ID',
    merchant_id     VARCHAR(20) COMMENT '商家ID',
    shop_id         VARCHAR(20) COMMENT '店铺ID',
    date_id         INT COMMENT '对账日期键',
    order_count     INT COMMENT '订单数',
    gmv             DECIMAL(14, 2) COMMENT '成交金额',
    refund_amount   DECIMAL(14, 2) COMMENT '退款金额',
    package_fee     DECIMAL(14, 2) COMMENT '包装费收入',
    subsidy_amount  DECIMAL(14, 2) COMMENT '平台补贴',
    commission_rate DECIMAL(6, 4) COMMENT '佣金费率',
    platform_income DECIMAL(14, 2) COMMENT '平台佣金收入',
    merchant_income DECIMAL(14, 2) COMMENT '商家应得收入',
    gross_profit    DECIMAL(14, 2) COMMENT '平台毛利',
    settle_amount   DECIMAL(14, 2) COMMENT '应结算金额',
    status          TINYINT DEFAULT 10 COMMENT '10待确认 20已确认 30已结算',
    KEY idx_fact_recon_merchant (merchant_id),
    KEY idx_fact_recon_date (date_id)
);

-- 对账费用明细：一行一个费用项
DROP TABLE IF EXISTS fact_reconciliation_detail;
CREATE TABLE fact_reconciliation_detail
(
    detail_id VARCHAR(40) PRIMARY KEY COMMENT '明细ID',
    recon_id  VARCHAR(40) COMMENT '对账单ID',
    fee_type  VARCHAR(20) COMMENT '费用类型 COMMISSION/GOODS/PACKAGE/REFUND',
    amount    DECIMAL(14, 2) COMMENT '费用金额',
    remark    VARCHAR(200) COMMENT '备注',
    KEY idx_fact_recon_detail_recon (recon_id)
);

-- 评价粒度：一行一条评价
DROP TABLE IF EXISTS fact_review;
CREATE TABLE fact_review
(
    review_id    VARCHAR(40) PRIMARY KEY COMMENT '评价ID',
    order_id     VARCHAR(30) COMMENT '订单号',
    customer_id  VARCHAR(20) COMMENT '客户ID',
    product_id   VARCHAR(20) COMMENT '商品ID',
    date_id      INT COMMENT '评价日期键',
    star_rating  TINYINT COMMENT '评分 1-5',
    is_anonymous TINYINT(1) COMMENT '是否匿名',
    has_reply    TINYINT(1) COMMENT '商家是否已回复',
    KEY idx_fact_review_product (product_id),
    KEY idx_fact_review_date (date_id)
);
