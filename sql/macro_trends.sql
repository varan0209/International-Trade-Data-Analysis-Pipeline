-- Macro Growth Trends using ship_year (guaranteed by runner.py)

WITH yearly AS (
  SELECT
    ship_year AS year,
    SUM(COALESCE(total_value_inr,0))   AS total_value_inr,
    SUM(COALESCE(duty_paid_inr,0))     AS duty_paid_inr,
    SUM(COALESCE(grand_total_inr,0))   AS grand_total_inr
  FROM shipments
  WHERE ship_year IS NOT NULL
  GROUP BY ship_year
)
SELECT
  this.year,
  this.total_value_inr,
  this.duty_paid_inr,
  this.grand_total_inr,
  CASE
    WHEN prev.total_value_inr IS NULL OR prev.total_value_inr = 0 THEN NULL
    ELSE 100.0 * (this.total_value_inr - prev.total_value_inr) / prev.total_value_inr
  END AS yoy_total_value_pct,
  CASE
    WHEN prev.duty_paid_inr IS NULL OR prev.duty_paid_inr = 0 THEN NULL
    ELSE 100.0 * (this.duty_paid_inr - prev.duty_paid_inr) / prev.duty_paid_inr
  END AS yoy_duty_paid_pct,
  CASE
    WHEN prev.grand_total_inr IS NULL OR prev.grand_total_inr = 0 THEN NULL
    ELSE 100.0 * (this.grand_total_inr - prev.grand_total_inr) / prev.grand_total_inr
  END AS yoy_grand_total_pct
FROM yearly this
LEFT JOIN yearly prev ON prev.year = this.year - 1
ORDER BY this.year;
