CREATE TABLE projects(id TEXT PRIMARY KEY, name TEXT, sha TEXT, media TEXT, created REAL, analysis TEXT, campaign TEXT);
CREATE TABLE revisions(id TEXT PRIMARY KEY, project TEXT REFERENCES projects, parent TEXT REFERENCES revisions, plan TEXT, created REAL, approved REAL);
CREATE TABLE jobs(id TEXT PRIMARY KEY, project TEXT REFERENCES projects, kind TEXT, payload TEXT, state TEXT, stage TEXT, done INTEGER, total INTEGER, created REAL, updated REAL, attempt INTEGER DEFAULT 0, error TEXT, result TEXT);
CREATE INDEX queue ON jobs(state,created);
CREATE TABLE campaigns(id TEXT PRIMARY KEY, body TEXT);
CREATE TABLE outcomes(id TEXT PRIMARY KEY, export TEXT REFERENCES jobs, body TEXT, created REAL);
CREATE TABLE requests(key TEXT, project TEXT, model TEXT, stage TEXT, created REAL, status TEXT, tokens INTEGER, estimate INTEGER);
CREATE TABLE profiles(id TEXT PRIMARY KEY, body TEXT);
PRAGMA user_version=1;
