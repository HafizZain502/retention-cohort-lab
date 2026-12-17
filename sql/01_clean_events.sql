-- Deduplicate retried deliveries: one row per event_id, keeping the earliest received copy.
-- Drop anything stamped at or after the cutoff (defensive; the snapshot should not contain it).
DROP TABLE IF EXISTS clean_events;
CREATE TABLE clean_events AS
WITH ranked AS (
    SELECT e.event_id, e.user_id, e.event_name, e.event_at_utc, e.received_at_utc,
           ROW_NUMBER() OVER (PARTITION BY e.event_id
                              ORDER BY unixepoch(e.received_at_utc), e.rowid) AS copy_no
    FROM raw_events AS e
)
SELECT r.event_id,
       r.user_id,
       r.event_name,
       unixepoch(r.event_at_utc)    AS event_ts,
       unixepoch(r.received_at_utc) AS received_ts
FROM ranked AS r
CROSS JOIN params AS p
WHERE r.copy_no = 1
  AND unixepoch(r.event_at_utc) < unixepoch(p.cutoff_utc);

CREATE INDEX idx_clean_events_user ON clean_events (user_id, event_name, event_ts);
