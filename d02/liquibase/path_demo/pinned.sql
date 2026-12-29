--liquibase formatted sql logicalFilePath:path_demo/pinned.sql

--changeset rohan:pinned
CREATE TABLE t04_pinned (order_id NUMBER);
--rollback DROP TABLE t04_pinned PURGE;
