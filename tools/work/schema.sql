-- The work database. It is the record, and works for a project without Git. Times are UTC text, such as 2026-12-27T21:05:00Z.
-- The server checks the allowed values of kind and stage: SQLite can't change a CHECK without rebuilding the table.
PRAGMA foreign_keys = ON;
PRAGMA user_version = 1;               -- raised by each later change to the tables

CREATE TABLE projects (
  id INTEGER PRIMARY KEY,
  key TEXT NOT NULL UNIQUE,            -- shootscroll
  title TEXT NOT NULL
);

CREATE TABLE epics (
  id INTEGER PRIMARY KEY,
  project_id INTEGER NOT NULL REFERENCES projects(id),
  key TEXT NOT NULL,                   -- work-queue
  title TEXT NOT NULL,
  page TEXT,                           -- docs/epics/work-queue.md
  position INTEGER NOT NULL,
  UNIQUE (project_id, key)
);

-- What a feature is, and where it stands now. Everything from stage on is worked out from updates.
CREATE TABLE features (
  id INTEGER PRIMARY KEY,
  project_id INTEGER NOT NULL REFERENCES projects(id),
  epic_id INTEGER REFERENCES epics(id),  -- empty when it isn't on the roadmap
  slug TEXT NOT NULL,
  title TEXT NOT NULL,
  summary TEXT,
  position INTEGER,
  kind TEXT,                           -- small-change, or empty
  stage TEXT NOT NULL DEFAULT 'planned',
  gates_passed INTEGER,
  next_step TEXT,
  reason TEXT,                         -- why it is parked or dropped
  blocked_reason TEXT,                 -- empty when it isn't blocked
  changed_at TEXT NOT NULL,
  UNIQUE (project_id, slug)
);

CREATE TABLE sessions (
  id INTEGER PRIMARY KEY,
  claude_session_id TEXT UNIQUE,       -- empty when it is only known by name, from a status file
  name TEXT,
  host TEXT,                           -- empty when unknown
  first_seen TEXT NOT NULL,
  last_seen TEXT NOT NULL
);
-- One row for each name without an ID
CREATE UNIQUE INDEX sessions_by_name ON sessions (name) WHERE claude_session_id IS NULL;

-- One copy of a project on a computer: a clone or a worktree. As last reported.
CREATE TABLE folders (
  id INTEGER PRIMARY KEY,
  project_id INTEGER NOT NULL REFERENCES projects(id),
  host TEXT NOT NULL,
  path TEXT NOT NULL,                  -- written one way, with gitops.norm
  branch TEXT,                         -- branch and commit are empty without Git
  commit_id TEXT,
  reported_at TEXT NOT NULL,
  UNIQUE (host, path)
);

-- One thing that happened.
CREATE TABLE updates (
  id INTEGER PRIMARY KEY,
  source_key TEXT NOT NULL UNIQUE,     -- the same report sent twice is stored once
  project_id INTEGER NOT NULL REFERENCES projects(id),
  feature_id INTEGER REFERENCES features(id),
  session_id INTEGER REFERENCES sessions(id),
  folder_id INTEGER REFERENCES folders(id),
  kind TEXT NOT NULL,                  -- stage or note. Later also review
  stage TEXT,
  gates_passed INTEGER,
  next_step TEXT,
  reason TEXT,
  blocked_reason TEXT,                 -- NULL: not mentioned. Empty text: the block was cleared
  message TEXT,
  branch TEXT,
  commit_id TEXT,                      -- the code when it was reported, not the final commit
  created_at TEXT NOT NULL,
  received_at TEXT NOT NULL
);
CREATE INDEX updates_by_feature ON updates (feature_id, created_at);

-- A picture that goes with an update.
CREATE TABLE attachments (
  id INTEGER PRIMARY KEY,
  update_id INTEGER NOT NULL REFERENCES updates(id),
  file TEXT NOT NULL,
  caption TEXT
);
