-- Direct standardization: apply the comparison cohort's channel return rates to the baseline
-- cohort's channel mix. Unavailable (NULL) when the comparison cohort is immature or any
-- channel present in the baseline is missing from the comparison. A missing stratum is never zero.
--   mix_effect  = observed_comparison - standardized_comparison
--   rate_effect = standardized_comparison - observed_baseline
DROP TABLE IF EXISTS standardized_comparison;
CREATE TABLE standardized_comparison AS
WITH seg AS (
    SELECT cohort_month, channel, users, returned, return_rate, mature
    FROM cohort_channel_retention WHERE channel <> 'all'
),
tot AS (
    SELECT cohort_month, users, returned, return_rate FROM cohort_channel_retention WHERE channel = 'all'
),
base AS (
    SELECT p.pair_id, s.channel,
           1.0 * s.users / SUM(s.users) OVER (PARTITION BY p.pair_id) AS weight
    FROM comparison_pairs AS p
    JOIN seg AS s ON s.cohort_month = p.baseline_cohort
),
joined AS (
    SELECT b.pair_id, b.channel, b.weight, c.return_rate AS comparison_rate
    FROM base AS b
    JOIN comparison_pairs AS p USING (pair_id)
    LEFT JOIN seg AS c ON c.cohort_month = p.comparison_cohort AND c.channel = b.channel
),
std AS (
    SELECT pair_id,
           CASE WHEN COUNT(comparison_rate) = COUNT(*)
                THEN SUM(weight * comparison_rate) END AS standardized_rate
    FROM joined GROUP BY pair_id
)
SELECT p.pair_id,
       p.baseline_cohort,
       p.comparison_cohort,
       tb.return_rate                              AS baseline_rate,
       tc.return_rate                              AS comparison_rate,
       s.standardized_rate,
       tc.return_rate - tb.return_rate             AS absolute_change,
       tc.return_rate - s.standardized_rate        AS mix_effect,
       s.standardized_rate - tb.return_rate        AS rate_effect
FROM comparison_pairs AS p
JOIN std AS s USING (pair_id)
LEFT JOIN tot AS tb ON tb.cohort_month = p.baseline_cohort
LEFT JOIN tot AS tc ON tc.cohort_month = p.comparison_cohort
ORDER BY p.pair_id;
