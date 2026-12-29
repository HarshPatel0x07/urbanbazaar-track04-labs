--liquibase formatted sql

--changeset rohan:002
INSERT INTO t04_sales (order_id, line_no, net_sales) VALUES (250000, 1, 88.00);
INSERT INTO t04_sales (order_id, line_no, net_sales) VALUES (250000, 2, 131.00);
--rollback DELETE FROM t04_sales WHERE order_id = 250000;
