--liquibase formatted sql

--changeset rohan:005
ALTER TABLE t04_sales ADD CONSTRAINT t04_sales_amount_ck CHECK (net_sales >= 0);
--rollback ALTER TABLE t04_sales DROP CONSTRAINT t04_sales_amount_ck;
