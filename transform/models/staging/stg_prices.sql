SELECT
    p.security_id,
    p.price_date,
    p.close_price / COALESCE(s.factor, 1) AS close_price,
    p.volume * COALESCE(s.factor, 1) AS volume,
    p.currency
FROM {{ source('raw', 'prices') }} AS p
LEFT JOIN {{ ref('stg_splits') }} AS s
    ON p.security_id = s.security_id
    AND (s.valid_from IS NULL OR p.price_date >= s.valid_from)
    AND p.price_date < s.valid_to
