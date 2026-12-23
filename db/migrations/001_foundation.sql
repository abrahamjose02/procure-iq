-- PostgreSQL 17. Bootstrap in a dedicated database as a provisioning administrator.
BEGIN;
CREATE ROLE pq_owner NOLOGIN;
CREATE ROLE pq_app NOLOGIN;
CREATE ROLE pq_auditor NOLOGIN;
CREATE SCHEMA pq AUTHORIZATION pq_owner;
SET LOCAL ROLE pq_owner;
SET LOCAL search_path = pq, pg_catalog;
ALTER DEFAULT PRIVILEGES REVOKE EXECUTE ON FUNCTIONS FROM PUBLIC;

CREATE TABLE tenants (
    tenant_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    display_name text NOT NULL
);
CREATE TABLE memberships (
    tenant_id uuid REFERENCES tenants,
    member_id uuid DEFAULT gen_random_uuid(),
    issuer text NOT NULL CHECK (issuer <> ''),
    subject text NOT NULL CHECK (subject <> ''),
    duty text NOT NULL CHECK (duty IN ('analyst','manager','auditor','admin')),
    limit_inr numeric(18,2) NOT NULL DEFAULT 0 CHECK (limit_inr >= 0 AND limit_inr <> 'NaN'),
    active boolean NOT NULL DEFAULT true,
    PRIMARY KEY (tenant_id, member_id),
    UNIQUE (tenant_id, issuer, subject),
    CHECK (duty = 'manager' OR limit_inr = 0)
);

CREATE TABLE documents (
    tenant_id uuid,
    document_id uuid DEFAULT gen_random_uuid(),
    uploaded_by uuid NOT NULL,
    object_key uuid NOT NULL DEFAULT gen_random_uuid(),
    object_version text NOT NULL,
    sha256 bytea NOT NULL CHECK (octet_length(sha256) = 32),
    scan text NOT NULL DEFAULT 'pending' CHECK (scan IN ('pending','clean','blocked')),
    PRIMARY KEY (tenant_id, document_id),
    FOREIGN KEY (tenant_id, uploaded_by) REFERENCES memberships,
    UNIQUE (tenant_id, sha256),
    UNIQUE (tenant_id, object_key, object_version)
);
CREATE TABLE invoices (
    tenant_id uuid,
    invoice_id uuid DEFAULT gen_random_uuid(),
    document_id uuid NOT NULL,
    current_revision integer NOT NULL DEFAULT 1,
    version bigint NOT NULL DEFAULT 1 CHECK (version > 0),
    state text NOT NULL DEFAULT 'received' CHECK (state IN
        ('received','extracting','review','pending','approved','declined','unknown','simulated')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, invoice_id),
    UNIQUE (tenant_id, document_id),
    FOREIGN KEY (tenant_id, document_id) REFERENCES documents
);
CREATE INDEX inbox ON invoices (tenant_id, state, created_at DESC, invoice_id DESC);

CREATE TABLE revisions (
    tenant_id uuid,
    invoice_id uuid,
    revision integer CHECK (revision > 0),
    author uuid NOT NULL,
    company text,
    supplier text,
    normalized_number text,
    fiscal_period text,
    total_inr numeric(18,2) CHECK (total_inr >= 0 AND total_inr <> 'NaN'),
    provenance jsonb NOT NULL DEFAULT '{}' CHECK (jsonb_typeof(provenance) = 'object'),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, invoice_id, revision),
    FOREIGN KEY (tenant_id, invoice_id) REFERENCES invoices,
    FOREIGN KEY (tenant_id, author) REFERENCES memberships
);
-- The first transaction inserts the invoice and its initial revision together.
ALTER TABLE invoices ADD FOREIGN KEY (tenant_id, invoice_id, current_revision)
    REFERENCES revisions DEFERRABLE INITIALLY DEFERRED;
CREATE INDEX duplicate_candidates ON revisions
    (tenant_id, company, supplier, normalized_number, fiscal_period);

CREATE TABLE lines (
    tenant_id uuid,
    invoice_id uuid,
    revision integer,
    line_no integer CHECK (line_no > 0),
    item text NOT NULL,
    quantity numeric(18,6) NOT NULL CHECK (quantity > 0 AND quantity <> 'NaN'),
    rate_inr numeric(18,6) NOT NULL CHECK (rate_inr >= 0 AND rate_inr <> 'NaN'),
    PRIMARY KEY (tenant_id, invoice_id, revision, line_no),
    FOREIGN KEY (tenant_id, invoice_id, revision) REFERENCES revisions
);
CREATE TABLE matches (
    tenant_id uuid,
    invoice_id uuid,
    revision integer,
    match_id uuid DEFAULT gen_random_uuid(),
    retrieved_at timestamptz NOT NULL,
    rule_version text NOT NULL,
    coverage_complete boolean NOT NULL,
    eligible boolean NOT NULL CHECK (NOT eligible OR coverage_complete),
    evidence jsonb NOT NULL CHECK (jsonb_typeof(evidence) = 'object'),
    PRIMARY KEY (tenant_id, invoice_id, revision, match_id),
    FOREIGN KEY (tenant_id, invoice_id, revision) REFERENCES revisions
);
CREATE TABLE cases (
    tenant_id uuid,
    case_id uuid DEFAULT gen_random_uuid(),
    invoice_id uuid NOT NULL,
    revision integer NOT NULL,
    match_id uuid NOT NULL,
    reason text NOT NULL,
    state text NOT NULL CHECK (state IN ('open','review','resolved','rejected')),
    assigned_to uuid,
    PRIMARY KEY (tenant_id, case_id),
    FOREIGN KEY (tenant_id, invoice_id, revision, match_id) REFERENCES matches,
    FOREIGN KEY (tenant_id, assigned_to) REFERENCES memberships
);
CREATE INDEX review_queue ON cases (tenant_id, state, assigned_to);
CREATE TABLE decisions (
    tenant_id uuid,
    invoice_id uuid,
    revision integer,
    match_id uuid,
    submitted_by uuid NOT NULL,
    decided_by uuid NOT NULL CHECK (decided_by <> submitted_by),
    approved boolean NOT NULL,
    policy_version text NOT NULL,
    reason text NOT NULL CHECK (btrim(reason) <> ''),
    decided_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, invoice_id, revision, match_id),
    FOREIGN KEY (tenant_id, invoice_id, revision, match_id) REFERENCES matches,
    FOREIGN KEY (tenant_id, submitted_by) REFERENCES memberships,
    FOREIGN KEY (tenant_id, decided_by) REFERENCES memberships,
    UNIQUE (tenant_id, invoice_id, revision, match_id, approved)
);

-- Stable row to lock even before the first reservation for a PO line.
CREATE TABLE order_lines (
    tenant_id uuid REFERENCES tenants,
    company text,
    po text,
    po_line text,
    lock_version bigint NOT NULL DEFAULT 0,
    PRIMARY KEY (tenant_id, company, po, po_line)
);
CREATE TABLE allocations (
    tenant_id uuid,
    invoice_id uuid,
    revision integer,
    line_no integer,
    company text,
    po text,
    po_line text,
    quantity numeric(18,6) NOT NULL CHECK (quantity > 0 AND quantity <> 'NaN'),
    state text NOT NULL CHECK (state IN ('reserved','released','simulated')),
    PRIMARY KEY (tenant_id, invoice_id, revision, line_no, company, po, po_line),
    FOREIGN KEY (tenant_id, invoice_id, revision, line_no) REFERENCES lines,
    FOREIGN KEY (tenant_id, company, po, po_line) REFERENCES order_lines
);
CREATE INDEX active_allocations ON allocations (tenant_id, company, po, po_line)
    WHERE state <> 'released';

CREATE TABLE requests (
    tenant_id uuid,
    request_key text CHECK (length(request_key) BETWEEN 1 AND 100),
    actor uuid NOT NULL,
    operation text NOT NULL,
    invoice_id uuid NOT NULL,
    expected_version bigint NOT NULL,
    payload_digest bytea NOT NULL CHECK (octet_length(payload_digest) = 32),
    outcome text NOT NULL,
    PRIMARY KEY (tenant_id, request_key),
    UNIQUE (tenant_id, request_key, invoice_id),
    FOREIGN KEY (tenant_id, actor) REFERENCES memberships,
    FOREIGN KEY (tenant_id, invoice_id) REFERENCES invoices
);
CREATE TABLE simulations (
    tenant_id uuid,
    invoice_id uuid,
    revision integer NOT NULL,
    match_id uuid NOT NULL,
    approved boolean NOT NULL DEFAULT true CHECK (approved),
    request_key text NOT NULL,
    reference uuid NOT NULL DEFAULT gen_random_uuid(),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, invoice_id),
    UNIQUE (tenant_id, reference),
    FOREIGN KEY (tenant_id, invoice_id, revision, match_id, approved) REFERENCES decisions
        (tenant_id, invoice_id, revision, match_id, approved),
    FOREIGN KEY (tenant_id, request_key, invoice_id) REFERENCES requests (tenant_id, request_key, invoice_id)
);
CREATE TABLE events (
    tenant_id uuid,
    invoice_id uuid,
    version bigint CHECK (version > 0),
    revision integer NOT NULL,
    actor uuid NOT NULL,
    occurred_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    correlation_id uuid NOT NULL,
    prior_state text,
    next_state text NOT NULL,
    reason text NOT NULL CHECK (btrim(reason) <> ''),
    PRIMARY KEY (tenant_id, invoice_id, version),
    FOREIGN KEY (tenant_id, invoice_id, revision) REFERENCES revisions,
    FOREIGN KEY (tenant_id, actor) REFERENCES memberships
);
CREATE TABLE jobs (
    tenant_id uuid,
    job_id uuid DEFAULT gen_random_uuid(),
    invoice_id uuid NOT NULL,
    revision integer NOT NULL,
    actor uuid NOT NULL,
    expected_version bigint NOT NULL CHECK (expected_version > 0),
    kind text NOT NULL,
    dedup_key text NOT NULL,
    status text NOT NULL DEFAULT 'ready' CHECK (status IN ('ready','leased','done','failed')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    run_after timestamptz NOT NULL DEFAULT now(),
    lease_token uuid,
    lease_until timestamptz,
    PRIMARY KEY (tenant_id, job_id),
    UNIQUE (tenant_id, dedup_key),
    CHECK ((status = 'leased') = (lease_token IS NOT NULL)
       AND (status = 'leased') = (lease_until IS NOT NULL)),
    FOREIGN KEY (tenant_id, invoice_id, revision) REFERENCES revisions,
    FOREIGN KEY (tenant_id, actor) REFERENCES memberships
);
CREATE INDEX ready_jobs ON jobs (tenant_id, run_after, job_id) WHERE status = 'ready';
CREATE INDEX expired_jobs ON jobs (tenant_id, lease_until) WHERE status = 'leased';

-- Context is set transaction-locally by trusted services after sign-in.
CREATE FUNCTION current_tenant() RETURNS uuid LANGUAGE sql STABLE AS $$
    SELECT nullif(current_setting('pq.tenant', true), '')::uuid
$$;
ALTER TABLE memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE memberships FORCE ROW LEVEL SECURITY;
CREATE POLICY own_membership ON memberships FOR SELECT USING (
    tenant_id = pq.current_tenant() AND active
    AND issuer = current_setting('pq.issuer', true)
    AND subject = current_setting('pq.subject', true)
);
CREATE FUNCTION current_member() RETURNS uuid LANGUAGE sql STABLE AS $$
    SELECT member_id FROM pq.memberships
    WHERE (current_user = 'pq_auditor' AND duty = 'auditor')
       OR (current_user = 'pq_app' AND duty IN ('analyst','manager'))
$$;

DO $$
DECLARE rel text;
BEGIN
    FOREACH rel IN ARRAY ARRAY['tenants','documents','invoices','revisions','lines',
        'matches','cases','decisions','order_lines','allocations','requests','simulations',
        'events','jobs']
    LOOP
        EXECUTE format('ALTER TABLE pq.%I ENABLE ROW LEVEL SECURITY', rel);
        EXECUTE format('ALTER TABLE pq.%I FORCE ROW LEVEL SECURITY', rel);
        EXECUTE format('CREATE POLICY tenant_scope ON pq.%I
            USING (tenant_id = pq.current_tenant() AND pq.current_member() IS NOT NULL)
            WITH CHECK (tenant_id = pq.current_tenant() AND pq.current_member() IS NOT NULL)', rel);
    END LOOP;
END $$;
CREATE POLICY event_actor ON events AS RESTRICTIVE FOR INSERT
    WITH CHECK (actor = pq.current_member());

-- Application checks the review history and refreshes ERP evidence. These policies
-- also enforce actor, delegated amount and revision at the storage boundary.
CREATE POLICY manager_decision ON decisions AS RESTRICTIVE FOR INSERT WITH CHECK (
    decided_by = pq.current_member() AND EXISTS (
        SELECT FROM pq.memberships m
        JOIN pq.invoices i USING (tenant_id)
        JOIN pq.revisions r ON (r.tenant_id,r.invoice_id,r.revision)
            = (i.tenant_id,i.invoice_id,i.current_revision)
        JOIN pq.matches x ON (x.tenant_id,x.invoice_id,x.revision)
            = (r.tenant_id,r.invoice_id,r.revision)
        WHERE m.duty = 'manager' AND m.member_id = decisions.decided_by
          AND (x.tenant_id,x.invoice_id,x.revision,x.match_id)
            = (decisions.tenant_id,decisions.invoice_id,decisions.revision,decisions.match_id)
          AND i.state = 'pending' AND x.eligible AND r.total_inr <= m.limit_inr
    )
);
CREATE POLICY manager_simulation ON simulations AS RESTRICTIVE FOR INSERT WITH CHECK (
    EXISTS (
        SELECT FROM pq.decisions d JOIN pq.invoices i USING (tenant_id,invoice_id)
        JOIN pq.memberships m ON (m.tenant_id,m.member_id) = (d.tenant_id,d.decided_by)
        JOIN pq.revisions r ON (r.tenant_id,r.invoice_id,r.revision)
            = (d.tenant_id,d.invoice_id,d.revision)
        WHERE (d.tenant_id,d.invoice_id,d.revision,d.match_id)
            = (simulations.tenant_id,simulations.invoice_id,simulations.revision,simulations.match_id)
          AND d.approved AND d.decided_by = pq.current_member() AND m.duty = 'manager'
          AND i.current_revision = d.revision AND i.state = 'approved' AND r.total_inr <= m.limit_inr
    )
);

GRANT USAGE ON SCHEMA pq TO pq_app, pq_auditor;
GRANT EXECUTE ON FUNCTION current_tenant(), current_member() TO pq_app, pq_auditor;
GRANT SELECT ON ALL TABLES IN SCHEMA pq TO pq_app;
GRANT SELECT ON tenants, memberships, invoices, revisions, lines, matches, cases,
    decisions, allocations, simulations, events TO pq_auditor;
GRANT INSERT ON documents, invoices, revisions, lines, matches, cases, decisions,
    order_lines, allocations, requests, simulations, events, jobs TO pq_app;
GRANT UPDATE (scan) ON documents TO pq_app;
GRANT UPDATE (state, current_revision, version) ON invoices TO pq_app;
GRANT UPDATE (state, assigned_to) ON cases TO pq_app;
GRANT UPDATE (lock_version) ON order_lines TO pq_app;
GRANT UPDATE (state) ON allocations TO pq_app;
GRANT UPDATE (outcome) ON requests TO pq_app;
GRANT UPDATE (status, attempts, run_after, lease_token, lease_until) ON jobs TO pq_app;
COMMIT;
