-- Tables added after schema.sql, made if missing each time the database is opened. user_version stays 1, so that an
-- older dashboard still opens the file: it never looks at these.

-- The project folders the dashboard lists. A removed project is only hidden, so its history stays.
CREATE TABLE IF NOT EXISTS project_folders (
  project_id INTEGER PRIMARY KEY REFERENCES projects(id),
  path TEXT NOT NULL,                  -- as the folder is written on disk
  hidden INTEGER NOT NULL DEFAULT 0,
  added_at TEXT NOT NULL
);
