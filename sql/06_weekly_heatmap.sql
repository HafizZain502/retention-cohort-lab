-- Share of members with a core_action in return week k = [first_action + 7k d, first_action + 7(k+1) d),
-- for k = 1..4. A cell is available only when week k has closed for every possible member.
DROP TABLE IF EXISTS weekly_heatmap;
CREATE TABLE weekly_heatmap AS
WITH RECURSIVE weeks(k) AS (
    SELECT 1 UNION ALL SELECT k + 1 FROM weeks WHERE k < 4
),
active AS (
    SELECT m.cohort_month, w.k,
           EXISTS (
               SELECT 1 FROM clean_events AS e
               WHERE e.user_id = m.user_id
                 AND e.event_name = 'core_action'
                 AND e.event_ts >= m.first_action_ts + 7 * w.k * 86400
                 AND e.event_ts <  m.first_action_ts + 7 * (w.k + 1) * 86400
           ) AS is_active
    FROM cohort_members AS m
    CROSS JOIN weeks AS w
)
SELECT a.cohort_month,
       a.k                                   AS return_week,
       COUNT(*)                              AS users,
       (c.cohort_end_ts + (p.activation_days + 7 * (a.k + 1)) * 86400
            <= unixepoch(p.cutoff_utc))       AS available,
       CASE WHEN c.cohort_end_ts + (p.activation_days + 7 * (a.k + 1)) * 86400
                 <= unixepoch(p.cutoff_utc)
            THEN SUM(a.is_active) END         AS active_users,
       CASE WHEN c.cohort_end_ts + (p.activation_days + 7 * (a.k + 1)) * 86400
                 <= unixepoch(p.cutoff_utc)
            THEN 1.0 * SUM(a.is_active) / COUNT(*) END AS active_rate
FROM active AS a
JOIN cohort_status AS c USING (cohort_month)
CROSS JOIN params AS p
GROUP BY a.cohort_month, a.k
ORDER BY a.cohort_month, a.k;
