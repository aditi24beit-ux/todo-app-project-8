
-- Task Activity Tracking Migration

-- 1. Add completion timestamp to existing tasks
ALTER TABLE tasks
ADD COLUMN IF NOT EXISTS completed_at TIMESTAMP NULL;

-- 2. Create task activity events table
CREATE TABLE IF NOT EXISTS task_events (
    id SERIAL PRIMARY KEY,

    task_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,

    event_type VARCHAR(30) NOT NULL,
    old_value TEXT NULL,
    new_value TEXT NULL,

    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_task_events_task
        FOREIGN KEY (task_id)
        REFERENCES tasks(id)
        ON DELETE CASCADE,

    CONSTRAINT fk_task_events_user
        FOREIGN KEY (user_id)
        REFERENCES users(id)
        ON DELETE CASCADE
);

-- 3. Create indexes for faster analytics queries
CREATE INDEX IF NOT EXISTS idx_task_events_task_id
ON task_events(task_id);

CREATE INDEX IF NOT EXISTS idx_task_events_user_id
ON task_events(user_id);

CREATE INDEX IF NOT EXISTS idx_task_events_created_at
ON task_events(created_at);

-- Migration completed
