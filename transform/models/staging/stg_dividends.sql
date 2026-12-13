SELECT
    ca.security_id,
    ca.action_date,
    ca.amount / COALESCE(s.factor, 1) AS amount,
    ca.currency
FROM {{ source('raw', 'corporate_actions') }} AS ca
LEFT JOIN {{ ref('stg_splits') }} AS s
    ON ca.security_id = s.security_id
    AND (s.valid_from IS NULL OR ca.action_date >= s.valid_from)
    AND ca.action_date < s.valid_to
WHERE ca.action_type = 'dividend'
