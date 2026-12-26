-- Draft for phase 3. Field names match the Markdown files used in phase 1.
PRAGMA foreign_keys = ON;

CREATE TABLE projects (
  id        INTEGER PRIMARY KEY,
  slug      TEXT NOT NULL UNIQUE,
  repo_path TEXT NOT NULL,
  profile   TEXT NOT NULL DEFAULT 'default'
);

CREATE TABLE features (
  id             INTEGER PRIMARY KEY,
  project_id     INTEGER NOT NULL REFERENCES projects(id),
  slug           TEXT NOT NULL,
  title          TEXT NOT NULL,
  position       INTEGER NOT NULL DEFAULT 0,
  state          TEXT NOT NULL DEFAULT 'design'
                 CHECK (state IN ('design','approved','building','ready_for_review','accepted')),
  blocked_reason TEXT,
  next_action    TEXT,
  approved_at    TEXT,
  accepted_at    TEXT,
  UNIQUE (project_id, slug)
);

CREATE TABLE criteria (
  id         INTEGER PRIMARY KEY,
  feature_id INTEGER NOT NULL REFERENCES features(id),
  code       TEXT NOT NULL,                -- AC-01
  text       TEXT NOT NULL,
  kind       TEXT NOT NULL CHECK (kind IN ('auto','human')),
  result     TEXT NOT NULL DEFAULT 'open' CHECK (result IN ('open','met','not_met')),
  evidence   TEXT,                         -- command and result, or the user's answer
  UNIQUE (feature_id, code)
);

CREATE TABLE slices (
  id               INTEGER PRIMARY KEY,
  feature_id       INTEGER NOT NULL REFERENCES features(id),
  number           INTEGER NOT NULL,
  title            TEXT NOT NULL,
  brief_path       TEXT NOT NULL,
  agent            TEXT NOT NULL CHECK (agent IN ('mechanic','builder')),
  state            TEXT NOT NULL DEFAULT 'todo'
                   CHECK (state IN ('todo','doing','checking','done')),
  blocked_reason   TEXT,
  claimed_by       TEXT,
  claim_expires_at TEXT,
  UNIQUE (feature_id, number)
);

CREATE TABLE slice_criteria (
  slice_id     INTEGER NOT NULL REFERENCES slices(id),
  criterion_id INTEGER NOT NULL REFERENCES criteria(id),
  PRIMARY KEY (slice_id, criterion_id)
);

CREATE TABLE slice_deps (
  slice_id   INTEGER NOT NULL REFERENCES slices(id),
  depends_on INTEGER NOT NULL REFERENCES slices(id),
  PRIMARY KEY (slice_id, depends_on),
  CHECK (slice_id <> depends_on)
);

CREATE TABLE decisions (
  id         INTEGER PRIMARY KEY,
  feature_id INTEGER NOT NULL REFERENCES features(id),
  slice_id   INTEGER REFERENCES slices(id),
  question   TEXT NOT NULL,
  chosen     TEXT NOT NULL,
  not_taken  TEXT NOT NULL,
  why        TEXT NOT NULL,
  to_switch  TEXT,
  made_by    TEXT NOT NULL,
  made_at    TEXT NOT NULL DEFAULT (datetime('now')),
  user_call  TEXT CHECK (user_call IN ('kept','reversed'))
);

CREATE TABLE documents (
  id         INTEGER PRIMARY KEY,
  project_id INTEGER NOT NULL REFERENCES projects(id),
  feature_id INTEGER REFERENCES features(id),
  kind       TEXT NOT NULL,                -- design, acceptance, map, other
  path       TEXT NOT NULL,
  summary    TEXT,
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (project_id, path)
);

-- One row per agent attempt, so cost and first-time passes can be measured.
CREATE TABLE runs (
  id            INTEGER PRIMARY KEY,
  slice_id      INTEGER REFERENCES slices(id),
  agent         TEXT NOT NULL,
  model         TEXT NOT NULL,
  started_at    TEXT NOT NULL DEFAULT (datetime('now')),
  finished_at   TEXT,
  outcome       TEXT CHECK (outcome IN ('passed','failed','blocked','abandoned')),
  input_tokens  INTEGER,
  output_tokens INTEGER,
  report        TEXT
);

-- Slices an agent may start now.
CREATE VIEW ready_slices AS
SELECT s.*
FROM slices s
JOIN features f ON f.id = s.feature_id
WHERE s.state = 'todo'
  AND s.blocked_reason IS NULL
  AND f.blocked_reason IS NULL
  AND f.state IN ('approved','building')
  AND NOT EXISTS (
    SELECT 1 FROM slice_deps d JOIN slices p ON p.id = d.depends_on
    WHERE d.slice_id = s.id AND p.state <> 'done')
ORDER BY f.position, s.number;
