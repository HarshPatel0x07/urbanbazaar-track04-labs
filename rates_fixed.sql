SELECT gst_rate_pct
FROM   tax_rules
WHERE  subcategory_id = :subcat
AND    valid_from <= :sold_on AND :sold_on <= valid_to
AND    min_unit_price <= :price
AND    (max_unit_price IS NULL OR :price <= max_unit_price)
