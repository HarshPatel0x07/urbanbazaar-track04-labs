--liquibase formatted sql

--changeset priya:008
ALTER TABLE t04_sales RENAME COLUMN net_sales TO net_revenue;
--rollback ALTER TABLE t04_sales RENAME COLUMN net_revenue TO net_sales;
