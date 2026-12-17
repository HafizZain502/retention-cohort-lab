-- Eligibility: external user whose first core_action falls in [signup, signup + activation_days).
-- Cohort = calendar month of signup in UTC. first_action_ts anchors the repeat window.
DROP TABLE IF EXISTS cohort_members;
CREATE TABLE cohort_members AS
WITH u AS (
    SELECT user_id,
           unixepoch(signup_at_utc)          AS signup_ts,
           strftime('%Y-%m', signup_at_utc)  AS cohort_month,
           channel,
           app_version
    FROM raw_users
    WHERE is_internal = 0
),
first_action AS (
    SELECT u.user_id, MIN(e.event_ts) AS first_action_ts
    FROM u
    CROSS JOIN params AS p
    JOIN clean_events AS e
      ON e.user_id = u.user_id
     AND e.event_name = 'core_action'
     AND e.event_ts >= u.signup_ts
     AND e.event_ts <  u.signup_ts + p.activation_days * 86400
    GROUP BY u.user_id
)
SELECT u.user_id, u.signup_ts, u.cohort_month, u.channel, u.app_version, f.first_action_ts
FROM u
JOIN first_action AS f USING (user_id);
