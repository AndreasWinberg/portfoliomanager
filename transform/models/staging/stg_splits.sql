SELECT
    security_id,
    LAG(split_date) OVER (PARTITION BY security_id ORDER BY split_date) AS valid_from,
    split_date AS valid_to,
    ROUND(EXP(SUM(LN(split_ratio)) OVER (PARTITION BY security_id ORDER BY split_date DESC)), 10) AS factor
FROM {{source('raw', 'splits')}}
