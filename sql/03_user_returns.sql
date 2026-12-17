-- Repeat event: any core_action in [first_action + window_start_days, first_action + window_end_days).
-- Other event types (session_start) do not count as a repeat of the meaningful action.
DROP TABLE IF EXISTS user_returns;
CREATE TABLE user_returns AS
SELECT m.*,
       EXISTS (
           SELECT 1 FROM clean_events AS e
           WHERE e.user_id = m.user_id
             AND e.event_name = 'core_action'
             AND e.event_ts >= m.first_action_ts + p.window_start_days * 86400
             AND e.event_ts <  m.first_action_ts + p.window_end_days * 86400
       ) AS returned
FROM cohort_members AS m
CROSS JOIN params AS p;
