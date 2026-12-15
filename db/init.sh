set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname billing <<'SQL'
\getenv identity_pass IDENTITY_SQL_PASS
\getenv billing_pass BILLING_SQL_PASS
CREATE ROLE identity_app LOGIN PASSWORD :'identity_pass';
CREATE ROLE billing_app LOGIN PASSWORD :'billing_pass';
CREATE TABLE accounts(username text PRIMARY KEY, hash text NOT NULL, role text NOT NULL, tenant text NOT NULL);
GRANT SELECT, INSERT, UPDATE(hash) ON accounts TO identity_app;

CREATE TABLE taxpayers(rtn varchar(14) PRIMARY KEY CHECK (rtn ~ '^[0-9]{14}$'), name text NOT NULL);
INSERT INTO taxpayers VALUES ('08010000000001','Empresa de demostración');
CREATE TABLE invoices(
  id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  tenant text NOT NULL,
  owner_id text NOT NULL,
  rtn varchar(14) NOT NULL REFERENCES taxpayers,
  monto_lps numeric(14,2) NOT NULL CHECK(monto_lps > 0),
  anulada boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO invoices(tenant,owner_id,rtn,monto_lps) VALUES
('HN-01','cliente_demo','08010000000001',12500),
('HN-01','facturador_demo','08010000000001',25001);
GRANT SELECT ON taxpayers TO billing_app;
GRANT SELECT, INSERT, UPDATE(anulada) ON invoices TO billing_app;
SQL
