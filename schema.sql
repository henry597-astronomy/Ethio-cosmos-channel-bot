CREATE TABLE IF NOT EXISTS sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_key TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  url TEXT NOT NULL,
  category TEXT NOT NULL,
  enabled INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS content_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_key TEXT NOT NULL,
  source_url TEXT NOT NULL,
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  topic TEXT NOT NULL,
  content_type TEXT NOT NULL,
  factuality TEXT NOT NULL,
  content_fingerprint TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS visuals (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  content_id INTEGER NOT NULL,
  visual_kind TEXT NOT NULL,
  visual_path TEXT,
  source_url TEXT,
  license_note TEXT NOT NULL,
  visual_fingerprint TEXT NOT NULL UNIQUE,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY(content_id) REFERENCES content_items(id)
);

CREATE TABLE IF NOT EXISTS published_posts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  content_id INTEGER NOT NULL,
  visual_id INTEGER NOT NULL,
  channel_id TEXT NOT NULL,
  telegram_message_id TEXT,
  mode TEXT NOT NULL,
  published_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(content_id, channel_id),
  FOREIGN KEY(content_id) REFERENCES content_items(id),
  FOREIGN KEY(visual_id) REFERENCES visuals(id)
);

CREATE INDEX IF NOT EXISTS idx_content_topic ON content_items(topic);
CREATE INDEX IF NOT EXISTS idx_published_at ON published_posts(published_at);
