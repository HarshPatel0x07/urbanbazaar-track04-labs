--liquibase formatted sql

--changeset rohan:013
ALTER TABLE t04_sales ADD (sales_channel VARCHAR2(10));
--rollback ALTER TABLE t04_sales DROP (sales_channel);
