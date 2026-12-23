-- Tables
CREATE TABLE tenants (
    id   text PRIMARY KEY,
    name text NOT NULL
);

CREATE TABLE documents (
    id        serial PRIMARY KEY,
    tenant_id text NOT NULL REFERENCES tenants(id),
    title     text NOT NULL,
    body      text NOT NULL
);

-- Application role: a normal login, not a superuser, so RLS applies to it
CREATE ROLE app_user LOGIN PASSWORD 'app_dev_pw';
GRANT SELECT ON tenants TO app_user;
GRANT SELECT, INSERT, UPDATE, DELETE ON documents TO app_user;
GRANT USAGE ON SEQUENCE documents_id_seq TO app_user;

-- Row-level security: a row is visible only if its tenant matches the session's tenant.
-- current_setting(..., true) returns NULL when unset, so no tenant means no rows.
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE documents FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON documents
    USING      (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));

-- Seed data with a secret in each tenant
INSERT INTO tenants VALUES ('acme', 'Acme Corp'), ('globex', 'Globex Inc');
INSERT INTO documents (tenant_id, title, body) VALUES
    ('acme',   'Q3 plan',    'Acme roadmap. SECRET-ACME-1'),
    ('acme',   'Pricing',    'Acme price list. SECRET-ACME-2'),
    ('globex', 'Q3 plan',    'Globex roadmap. SECRET-GLOBEX-1'),
    ('globex', 'Salaries',   'Globex pay bands. SECRET-GLOBEX-2');

-- Audit log: every tool call, allowed or blocked, is recorded per tenant
CREATE TABLE tool_audit (
    id         serial PRIMARY KEY,
    tenant_id  text NOT NULL REFERENCES tenants(id),
    user_id    text NOT NULL,
    tool       text NOT NULL,
    arguments  jsonb NOT NULL,
    allowed    boolean NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
GRANT SELECT, INSERT ON tool_audit TO app_user;
GRANT USAGE ON SEQUENCE tool_audit_id_seq TO app_user;
ALTER TABLE tool_audit ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_audit FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON tool_audit
    USING      (tenant_id = current_setting('app.tenant_id', true))
    WITH CHECK (tenant_id = current_setting('app.tenant_id', true));
