-- A cohort is mature only when every possible member's window has closed before the cutoff:
--   end of signup month + activation_days + window_end_days <= cutoff.
-- Membership is final once end of signup month + activation_days <= cutoff.
DROP TABLE IF EXISTS cohort_status;
CREATE TABLE cohort_status AS
WITH months AS (
    SELECT DISTINCT strftime('%Y-%m', signup_at_utc) AS cohort_month FROM raw_users
)
SELECT m.cohort_month,
       unixepoch(m.cohort_month || '-01')               AS cohort_start_ts,
       unixepoch(m.cohort_month || '-01', '+1 month')   AS cohort_end_ts,
       (unixepoch(m.cohort_month || '-01', '+1 month') + p.activation_days * 86400
            <= unixepoch(p.cutoff_utc))                                        AS membership_final,
       (unixepoch(m.cohort_month || '-01', '+1 month')
            + (p.activation_days + p.window_end_days) * 86400
            <= unixepoch(p.cutoff_utc))                                        AS mature
FROM months AS m
CROSS JOIN params AS p;
