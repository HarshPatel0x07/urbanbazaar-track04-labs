CREATE OR REPLACE VIEW neha_revenue AS
SELECT order_id, SUM(net_sales) AS revenue FROM t04_sales GROUP BY order_id;
