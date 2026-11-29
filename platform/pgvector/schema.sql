CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS evidence_embeddings (tenant_id TEXT NOT NULL, evidence_id TEXT NOT NULL, embedding vector(768) NOT NULL, PRIMARY KEY(tenant_id,evidence_id));
ALTER TABLE evidence_embeddings ENABLE ROW LEVEL SECURITY;
ALTER TABLE evidence_embeddings FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_embeddings ON evidence_embeddings USING (tenant_id=current_setting('aegis.tenant_id',true)) WITH CHECK (tenant_id=current_setting('aegis.tenant_id',true));
