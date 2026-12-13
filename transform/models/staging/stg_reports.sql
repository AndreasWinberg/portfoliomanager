WITH report_tickers AS (
    SELECT company_id, MIN(ticker) AS ticker
    FROM {{ source('raw', 'securities') }}
    WHERE ticker IS NOT NULL
    GROUP BY company_id
),

company_splits AS (
    SELECT DISTINCT t.company_id, sp.split_date, sp.split_ratio
    FROM report_tickers AS t
    JOIN {{ source('raw', 'securities') }} AS s ON s.ticker = t.ticker
    JOIN {{ source('raw', 'splits') }} AS sp ON sp.security_id = s.id
)

SELECT
    r.company_id,
    r.report_date,
    r.period_end,
    r.shares * COALESCE((
        SELECT ROUND(EXP(SUM(LN(c.split_ratio))), 10)
        FROM company_splits AS c
        WHERE c.company_id = r.company_id
            AND c.split_date > r.period_end
    ), 1) AS shares,
    r.net_income_parent,
    r.total_equity,
    r.revenue,
    r.assets,
    r.debt,
    r.currency
FROM {{ source('raw', 'reports') }} AS r
WHERE r.report_type = 'annual'
