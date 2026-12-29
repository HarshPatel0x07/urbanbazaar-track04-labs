--liquibase formatted sql

--changeset rohan:001
CREATE TABLE t04_sales (
  order_id  NUMBER       NOT NULL,
  line_no   NUMBER       NOT NULL,
  net_sales NUMBER(12,2) NOT NULL,
  CONSTRAINT t04_sales_pk PRIMARY KEY (order_id, line_no)
);
--rollback DROP TABLE t04_sales PURGE;
