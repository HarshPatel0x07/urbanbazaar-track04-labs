--liquibase formatted sql

--changeset rohan:004 context:dev
INSERT INTO t04_sales (order_id, line_no, net_sales) VALUES (999001, 1, 999.00);
--rollback DELETE FROM t04_sales WHERE order_id = 999001;
