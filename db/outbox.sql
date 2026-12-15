CREATE TABLE IF NOT EXISTS audit_outbox (
    id text PRIMARY KEY,
    payload jsonb NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
GRANT INSERT, SELECT, DELETE ON audit_outbox TO billing_app;
