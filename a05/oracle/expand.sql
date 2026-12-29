SET FEEDBACK ON
SET LINESIZE 96
SET PAGESIZE 50
SET ECHO ON
SELECT COUNT(*) AS lines, SUM(gst) AS gst FROM partner_lines;
ALTER TABLE partner_lines ADD (tax_amount NUMBER(12,2) NOT NULL);
CREATE TABLE trial AS SELECT * FROM partner_lines WHERE order_id = 250000;
ALTER TABLE trial ADD (tax_amount NUMBER(12,2) DEFAULT 0 NOT NULL);
SELECT order_id, line_no, gst, tax_amount FROM trial ORDER BY line_no;
ALTER TABLE partner_lines ADD (tax_amount NUMBER(12,2), taxable_amount NUMBER(12,2));
INSERT INTO partner_lines (order_id, line_no, business_date, gross, gst)
  VALUES (999999, 1, DATE '2025-09-30', 88.00, 4.19);
SELECT order_id, gst, NVL(TO_CHAR(tax_amount), 'NULL') AS tax_amount
  FROM partner_lines WHERE order_id = 999999;
ROLLBACK;
ALTER TABLE partner_lines ADD CONSTRAINT tax_filled CHECK (tax_amount IS NOT NULL) ENABLE NOVALIDATE;
INSERT INTO partner_lines (order_id, line_no, business_date, gross, gst)
  VALUES (999999, 1, DATE '2025-09-30', 88.00, 4.19);
ALTER TABLE partner_lines DROP CONSTRAINT tax_filled;
UPDATE partner_lines SET tax_amount = gst, taxable_amount = gross - gst
  WHERE business_date = DATE '2025-09-30';
SELECT COUNT(*) AS lines, SUM(tax_amount) AS tax_amount, SUM(gst) AS invoice_gst,
       SUM(CASE WHEN tax_amount = gst THEN 0 ELSE 1 END) AS unlike
  FROM partner_lines WHERE business_date = DATE '2025-09-30';
COMMIT;
EXIT
