-- Tool Registry Schema

CREATE TABLE IF NOT EXISTS servers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT UNIQUE NOT NULL,
    transport   TEXT NOT NULL DEFAULT 'stdio',  -- stdio | sse
    command     TEXT,
    args        TEXT,                            -- JSON array
    env         TEXT,                            -- JSON object
    status      TEXT NOT NULL DEFAULT 'pending', -- pending | connected | error | offline
    tool_count  INTEGER DEFAULT 0,
    last_seen   TIMESTAMP,
    created_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS tools (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    server_name     TEXT NOT NULL,
    original_name   TEXT NOT NULL,
    qualified_name  TEXT UNIQUE NOT NULL,        -- server__tool (namespaced)
    description     TEXT,
    input_schema    TEXT,                        -- JSON
    is_active       BOOLEAN DEFAULT 1,
    priority        INTEGER DEFAULT 0,           -- higher wins conflict
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (server_name) REFERENCES servers(name)
);

CREATE TABLE IF NOT EXISTS conflicts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    tool_name       TEXT NOT NULL,               -- original conflicting name
    server_names    TEXT NOT NULL,               -- JSON array of servers that have it
    resolution      TEXT NOT NULL,               -- 'namespaced' | 'priority_winner'
    winner          TEXT,                        -- winning qualified_name
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS executions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    tool_name       TEXT NOT NULL,
    arguments       TEXT,                        -- JSON
    result          TEXT,                        -- JSON
    success         BOOLEAN,
    latency_ms      REAL,
    error           TEXT,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS workflows (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    workflow_name   TEXT NOT NULL,
    input           TEXT,                        -- JSON
    output          TEXT,                        -- JSON
    steps           TEXT,                        -- JSON array of step details
    success         BOOLEAN,
    latency_ms      REAL,
    created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_tools_server   ON tools(server_name);
CREATE INDEX IF NOT EXISTS idx_tools_active   ON tools(is_active);
CREATE INDEX IF NOT EXISTS idx_exec_tool      ON executions(tool_name);
CREATE INDEX IF NOT EXISTS idx_exec_created   ON executions(created_at);
