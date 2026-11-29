CREATE TABLE IF NOT EXISTS incidents (tenant_id TEXT NOT NULL, incident_id TEXT NOT NULL, status TEXT NOT NULL, document JSONB NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(), PRIMARY KEY (tenant_id,incident_id));
ALTER TABLE incidents ENABLE ROW LEVEL SECURITY;
ALTER TABLE incidents FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_access ON incidents USING (tenant_id = current_setting('aegis.tenant_id', true)) WITH CHECK (tenant_id = current_setting('aegis.tenant_id', true));
