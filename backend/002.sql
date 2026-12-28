ALTER TABLE revisions ADD COLUMN context TEXT NOT NULL DEFAULT '{}';
PRAGMA user_version=2;
