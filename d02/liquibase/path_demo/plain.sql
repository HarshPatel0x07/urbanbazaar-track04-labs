--liquibase formatted sql

--changeset rohan:plain
CREATE TABLE t04_plain (order_id NUMBER);
--rollback DROP TABLE t04_plain PURGE;
