--liquibase formatted sql

--changeset priya:012
--preconditions onFail:HALT
--precondition-sql-check expectedResult:0 SELECT COUNT(*) FROM t04_sales WHERE net_revenue IS NULL OR net_revenue <> net_sales
ALTER TABLE t04_sales MODIFY (net_revenue NOT NULL);
--rollback ALTER TABLE t04_sales MODIFY (net_revenue NULL);
