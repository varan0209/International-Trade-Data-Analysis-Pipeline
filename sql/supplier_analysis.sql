-- Supplier status using ship_year (guaranteed by runner.py)

WITH supplier_years AS (
  SELECT
    COALESCE(supplier_name_and_address, 'UNKNOWN') AS supplier,
    ship_year AS year
  FROM shipments
  WHERE ship_year IS NOT NULL
  GROUP BY supplier, ship_year
),
agg AS (
  SELECT
    supplier,
    MIN(year) AS first_year,
    MAX(year) AS last_year,
    SUM(CASE WHEN year = 2025 THEN 1 ELSE 0 END) AS has_2025
  FROM supplier_years
  GROUP BY supplier
)
SELECT
  supplier,
  first_year,
  last_year,
  CASE
    WHEN has_2025 > 0 THEN 'Active'
    WHEN has_2025 = 0 AND last_year < 2025 THEN 'Churned'
    ELSE 'Unknown'
  END AS status_2025
FROM agg
ORDER BY supplier;
