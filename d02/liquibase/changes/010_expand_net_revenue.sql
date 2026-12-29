--liquibase formatted sql

--changeset priya:010
ALTER TABLE t04_sales ADD (net_revenue NUMBER(12,2));
--rollback ALTER TABLE t04_sales DROP (net_revenue);

--changeset priya:010-bridge endDelimiter:/
CREATE OR REPLACE TRIGGER t04_sales_bridge
BEFORE INSERT OR UPDATE ON t04_sales
FOR EACH ROW
BEGIN
  IF INSERTING THEN
    :NEW.net_revenue := NVL(:NEW.net_revenue, :NEW.net_sales);
    :NEW.net_sales := NVL(:NEW.net_sales, :NEW.net_revenue);
  ELSIF UPDATING('NET_SALES') THEN
    :NEW.net_revenue := :NEW.net_sales;
  ELSIF UPDATING('NET_REVENUE') THEN
    :NEW.net_sales := :NEW.net_revenue;
  END IF;
END;
/
--rollback DROP TRIGGER t04_sales_bridge;
