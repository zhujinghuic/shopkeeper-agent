-- ============================================================
-- 36_fact_review.sql | shop.order_reviews -> dw.fact_review
--
-- 粒度：一行一条评价。
--
-- has_reply 是派生列：reply_content 非空即视为已回复。
-- 评价正文（content）和回复正文不进数仓 —— 长文本会让向量检索被评论内容污染，
-- 而且「评价说了什么」不属于结构化分析，真要看得回业务库。
-- ============================================================

DELETE FROM dw.fact_review;

INSERT INTO dw.fact_review (review_id, order_id, customer_id, product_id,
                            date_id, star_rating, is_anonymous, has_reply)
SELECT review_id,
       order_id,
       customer_id,
       product_id,
       CAST(DATE_FORMAT(review_time, '%Y%m%d') AS UNSIGNED) AS date_id,
       star_rating,
       is_anonymous,
       CASE WHEN reply_content IS NULL OR TRIM(reply_content) = '' THEN 0 ELSE 1 END AS has_reply
FROM shop.order_reviews;
