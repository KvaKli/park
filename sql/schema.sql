PRAGMA foreign_keys = ON;

CREATE TABLE attraction (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL UNIQUE,
  min_height_cm INTEGER NOT NULL CHECK (min_height_cm BETWEEN 0 AND 250),
  status TEXT NOT NULL CHECK (status IN ('CLOSED','OPEN','MAINTENANCE'))
) STRICT;

CREATE TABLE operator (
  id INTEGER PRIMARY KEY,
  name TEXT NOT NULL
) STRICT;

CREATE TABLE qualification (
  operator_id INTEGER NOT NULL REFERENCES operator(id),
  attraction_id INTEGER NOT NULL REFERENCES attraction(id),
  valid_until INTEGER NOT NULL CHECK (valid_until > 0),
  PRIMARY KEY (operator_id, attraction_id)
) STRICT;

CREATE TABLE ticket (
  code TEXT PRIMARY KEY NOT NULL,
  attraction_id INTEGER NOT NULL REFERENCES attraction(id),
  valid_until INTEGER NOT NULL CHECK (valid_until > 0),
  status TEXT NOT NULL CHECK (status IN ('PAID','USED','REFUNDED')),
  UNIQUE (code, attraction_id)
) STRICT;

CREATE TABLE admission_log (
  request_id TEXT PRIMARY KEY NOT NULL,
  attraction_id INTEGER NOT NULL REFERENCES attraction(id),
  operator_id INTEGER NOT NULL REFERENCES operator(id),
  ticket_input TEXT NOT NULL,
  accepted_ticket TEXT,
  height_cm INTEGER NOT NULL CHECK (height_cm BETWEEN 1 AND 250),
  requested_at INTEGER NOT NULL CHECK (requested_at > 0),
  result TEXT NOT NULL CHECK (result IN (
    'ADMITTED','NOT_OPEN','NOT_QUALIFIED','INVALID_TICKET','HEIGHT_TOO_LOW'
  )),
  FOREIGN KEY (accepted_ticket, attraction_id) REFERENCES ticket(code, attraction_id),
  UNIQUE (accepted_ticket),
  CHECK ((result = 'ADMITTED' AND accepted_ticket IS NOT NULL AND accepted_ticket = ticket_input)
      OR (result <> 'ADMITTED' AND accepted_ticket IS NULL))
) STRICT;

CREATE TABLE status_event (
  id INTEGER PRIMARY KEY,
  attraction_id INTEGER NOT NULL REFERENCES attraction(id),
  changed_at INTEGER NOT NULL CHECK (changed_at > 0),
  old_status TEXT NOT NULL CHECK (old_status IN ('CLOSED','OPEN','MAINTENANCE')),
  new_status TEXT NOT NULL CHECK (new_status IN ('CLOSED','OPEN','MAINTENANCE')),
  CHECK (old_status <> new_status)
) STRICT;

CREATE INDEX admission_by_ride_time ON admission_log(attraction_id, requested_at);
CREATE INDEX event_by_ride_time ON status_event(attraction_id, changed_at);
