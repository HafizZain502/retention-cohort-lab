-- Return counts by cohort, channel and app version, used to show how wide small segments are.
-- Same maturity rule as 05: NULL rates for immature cohorts.
DROP TABLE IF EXISTS version_segments;
CREATE TABLE version_segments AS
SELECT r.cohort_month,
       r.channel,
       r.app_version,
       COUNT(*)                                                     AS users,
       CASE WHEN c.mature = 1 THEN SUM(r.returned) END              AS returned,
       CASE WHEN c.mature = 1 THEN 1.0 * SUM(r.returned) / COUNT(*) END AS return_rate
FROM user_returns AS r
JOIN cohort_status AS c USING (cohort_month)
GROUP BY r.cohort_month, r.channel, r.app_version
ORDER BY r.cohort_month, r.channel, r.app_version;
