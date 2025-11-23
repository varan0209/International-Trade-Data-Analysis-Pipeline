-- Pareto: Top 25 HSN codes by total_value_inr, with share and Others
-- my note: materializes a temp table 'hsn_ranked' for downstream plotting.

WITH hsn_totals AS (
    SELECT
        COALESCE(hsn_code,'UNKNOWN') AS hsn_code,
        SUM(COALESCE(total_value_inr,0)) AS total_value_inr
    FROM shipments
    GROUP BY COALESCE(hsn_code,'UNKNOWN')
),
ordered AS (
    SELECT
        hsn_code,
        total_value_inr,
        total_value_inr * 1.0 / (SELECT SUM(total_value_inr) FROM hsn_totals) AS share_of_total
    FROM hsn_totals
    ORDER BY total_value_inr DESC
),
top_25 AS (
    SELECT * FROM ordered LIMIT 25
),
others AS (
    SELECT
        'OTHERS' AS hsn_code,
        SUM(total_value_inr) AS total_value_inr,
        SUM(share_of_total) AS share_of_total
    FROM ordered
    WHERE hsn_code NOT IN (SELECT hsn_code FROM top_25)
)
SELECT * FROM top_25
UNION ALL
SELECT * FROM others
ORDER BY total_value_inr DESC;
