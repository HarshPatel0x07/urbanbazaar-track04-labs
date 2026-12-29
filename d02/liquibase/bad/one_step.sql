--liquibase formatted sql

--changeset rohan:required-revenue
ALTER TABLE t04_sales ADD (net_revenue NUMBER(12,2));
ALTER TABLE t04_sales MODIFY (net_revenue NOT NULL);
--rollback ALTER TABLE t04_sales DROP (net_revenue);
