--liquibase formatted sql

--changeset priya:006
CREATE INDEX t04_sales_amount_ix ON t04_sales (net_sales);
--rollback DROP INDEX t04_sales_amount_ix;
