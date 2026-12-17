-- Users, returners and return rate per cohort and channel, plus an 'all' row per cohort.
-- return_rate is NULL (unavailable) for immature cohorts; returned_so_far is kept for transparency
-- but must not be compared with mature cohorts.
DROP TABLE IF EXISTS cohort_channel_retention;
CREATE TABLE cohort_channel_retention AS
WITH seg AS (
    SELECT cohort_month, channel, COUNT(*) AS users, SUM(returned) AS returned_so_far
    FROM user_returns GROUP BY cohort_month, channel
    UNION ALL
    SELECT cohort_month, 'all', COUNT(*), SUM(returned)
    FROM user_returns GROUP BY cohort_month
)
SELECT s.cohort_month,
       s.channel,
       s.users,
       s.returned_so_far,
       c.mature,
       c.membership_final,
       CASE WHEN c.mature = 1 THEN s.returned_so_far END                  AS returned,
       CASE WHEN c.mature = 1 THEN 1.0 * s.returned_so_far / s.users END  AS return_rate
FROM seg AS s
JOIN cohort_status AS c USING (cohort_month)
ORDER BY s.cohort_month, CASE s.channel WHEN 'all' THEN 0 WHEN 'organic' THEN 1 ELSE 2 END;
