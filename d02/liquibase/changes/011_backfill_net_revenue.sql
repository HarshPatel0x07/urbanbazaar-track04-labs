--liquibase formatted sql

--changeset priya:011
UPDATE t04_sales SET net_revenue = net_sales WHERE net_revenue IS NULL;
--rollback empty
