--liquibase formatted sql

--changeset priya:007
COMMENT ON TABLE t04_sales IS 'Revenue lines for the daily summary';
--rollback COMMENT ON TABLE t04_sales IS '';
