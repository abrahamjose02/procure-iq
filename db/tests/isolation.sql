-- The bootstrap connection seeds two tenants. All operational queries switch roles.
SET search_path = pq, pg_catalog;
INSERT INTO tenants VALUES
 ('00000000-0000-0000-0000-000000000001','A'),
 ('00000000-0000-0000-0000-000000000002','B');
INSERT INTO memberships(tenant_id, member_id, issuer, subject, duty, active)
SELECT tenant_id, tenant_id, 'test', display_name, 'analyst', true FROM tenants;
INSERT INTO memberships(tenant_id, issuer, subject, duty, active)
SELECT tenant_id, 'test', subject, duty, active FROM tenants CROSS JOIN
 (VALUES ('disabled','analyst',false), ('audit','auditor',true), ('manager','manager',true))
 AS users(subject,duty,active);

INSERT INTO memberships(tenant_id, issuer, subject, duty, limit_inr)
 SELECT tenant_id,'test','junior','manager',4999999 FROM tenants;
UPDATE memberships SET limit_inr=5000000 WHERE subject='manager';
CREATE FUNCTION pg_temp.ensure(ok boolean, label text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    IF ok IS DISTINCT FROM true THEN RAISE EXCEPTION 'FAIL %', label; END IF;
    RAISE NOTICE 'PASS %', label;
END $$;
CREATE FUNCTION pg_temp.denied(stmt text, expected text, label text) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    BEGIN
        EXECUTE stmt;
    EXCEPTION WHEN OTHERS THEN
        IF SQLSTATE <> expected THEN RAISE; END IF;
        RAISE NOTICE 'PASS %', label;
        RETURN;
    END;
    RAISE EXCEPTION 'FAIL %', label;
END $$;

SET ROLE pq_app;
SELECT pg_temp.ensure((SELECT count(*) FROM tenants)=0,'no context');
BEGIN;
SET LOCAL pq.tenant='00000000-0000-0000-0000-000000000001';
SET LOCAL pq.issuer='test';
SET LOCAL pq.subject='A';
SELECT pg_temp.ensure((SELECT count(*) FROM tenants)=1,'one tenant');
INSERT INTO documents(tenant_id,document_id,uploaded_by,object_version,sha256)
 VALUES(current_tenant(),current_tenant(),current_member(),'v1',decode(repeat('ab',32),'hex'));
INSERT INTO invoices(tenant_id,invoice_id,document_id)
 VALUES(current_tenant(),current_tenant(),current_tenant());
INSERT INTO revisions(tenant_id,invoice_id,revision,author,total_inr)
 VALUES(current_tenant(),current_tenant(),1,current_member(),5000000);
INSERT INTO events(tenant_id,invoice_id,version,revision,actor,correlation_id,next_state,reason)
 VALUES(current_tenant(),current_tenant(),1,1,current_member(),gen_random_uuid(),'received','Upload');
INSERT INTO jobs(tenant_id,invoice_id,revision,actor,expected_version,kind,dedup_key)
 VALUES(current_tenant(),current_tenant(),1,current_member(),1,'scan','file1');
SELECT pg_temp.denied('UPDATE events SET reason=''rewrite''','42501','immutable events');
SELECT pg_temp.denied('DELETE FROM revisions','42501','immutable revisions');
SELECT pg_temp.denied('UPDATE memberships SET duty=''manager''','42501','no self-promotion');
SELECT pg_temp.denied('INSERT INTO jobs SELECT tenant_id,gen_random_uuid(),invoice_id,revision,
 actor,expected_version,kind,dedup_key FROM jobs','23505','unique job');
SELECT pg_temp.denied('INSERT INTO documents(tenant_id,uploaded_by,object_version,sha256)
 SELECT tenant_id,uploaded_by,object_version,sha256 FROM documents','23505','duplicate upload');
INSERT INTO matches VALUES(current_tenant(),current_tenant(),1,current_tenant(),now(),'v1',true,true,'{}');
SELECT pg_temp.denied('INSERT INTO decisions VALUES(current_tenant(),current_tenant(),1,
 current_tenant(),current_member(),current_member(),true,''v1'',''self'')','42501','analyst cannot decide');
UPDATE invoices SET state='pending';
SET LOCAL pq.subject='junior';
SELECT pg_temp.denied('INSERT INTO decisions VALUES(current_tenant(),current_tenant(),1,
 current_tenant(),current_tenant(),current_member(),true,''v1'',''over limit'')','42501','delegated limit');
SET LOCAL pq.subject='manager';
SELECT pg_temp.denied('INSERT INTO decisions VALUES(current_tenant(),current_tenant(),1,
 current_tenant(),current_member(),current_member(),true,''v1'',''self'')','23514','self-approval');
INSERT INTO decisions VALUES(current_tenant(),current_tenant(),1,current_tenant(),
 current_tenant(),current_member(),true,'v1','Independent review');
INSERT INTO requests VALUES(current_tenant(),'post-1',current_member(),'simulate',
 current_tenant(),1,decode(repeat('ef',32),'hex'),'pending');
SELECT pg_temp.denied('INSERT INTO simulations(tenant_id,invoice_id,revision,match_id,request_key)
 VALUES(current_tenant(),current_tenant(),1,current_tenant(),''post-1'')','42501','requires approved state');
UPDATE invoices SET state='approved';
INSERT INTO simulations(tenant_id,invoice_id,revision,match_id,request_key)
 VALUES(current_tenant(),current_tenant(),1,current_tenant(),'post-1');
SELECT pg_temp.denied('INSERT INTO simulations(tenant_id,invoice_id,revision,match_id,request_key)
 VALUES(current_tenant(),current_tenant(),1,current_tenant(),''post-1'')','23505','one simulation per invoice');
SET LOCAL pq.subject='A';
SELECT pg_temp.denied('INSERT INTO events VALUES(current_tenant(),current_tenant(),2,1,
 gen_random_uuid(),now(),gen_random_uuid(),NULL,''review'',''spoof'')','42501','actor binding');
COMMIT;
SELECT pg_temp.ensure(current_tenant() IS NULL AND (SELECT count(*) FROM invoices)=0,'commit clears context');
BEGIN;
SET LOCAL pq.tenant='00000000-0000-0000-0000-000000000002';
SET LOCAL pq.issuer='test';
SET LOCAL pq.subject='A';
SELECT pg_temp.ensure(current_member() IS NULL AND (SELECT count(*) FROM tenants)=0,'wrong tenant');
SET LOCAL pq.subject='disabled';
SELECT pg_temp.ensure(current_member() IS NULL,'disabled membership');
SET LOCAL pq.subject='B';
SET LOCAL pq.issuer='other';
SELECT pg_temp.ensure(current_member() IS NULL,'wrong issuer');
SET LOCAL pq.issuer='test';
SELECT pg_temp.ensure((SELECT display_name FROM tenants)='B'
 AND NOT EXISTS(SELECT FROM invoices) AND NOT EXISTS(SELECT FROM documents)
 AND NOT EXISTS(SELECT FROM events) AND NOT EXISTS(SELECT FROM jobs),'isolated operational rows');
WITH changed AS (UPDATE invoices SET state='review' RETURNING 1)
 SELECT pg_temp.ensure(NOT EXISTS(SELECT FROM changed),'cross-tenant update invisible');
SELECT pg_temp.denied('INSERT INTO documents(tenant_id,uploaded_by,object_version,sha256)
 VALUES(''00000000-0000-0000-0000-000000000001'',current_member(),''v1'',decode(repeat(''cd'',32),''hex''))',
 '42501','cross-tenant insert');
SELECT pg_temp.denied('INSERT INTO invoices(tenant_id,document_id)
 VALUES(current_tenant(),''00000000-0000-0000-0000-000000000001'')','23503','cross-tenant foreign key');
INSERT INTO documents(tenant_id,document_id,uploaded_by,object_version,sha256)
 VALUES(current_tenant(),current_tenant(),current_member(),'v1',decode(repeat('ab',32),'hex'));
INSERT INTO invoices(tenant_id,invoice_id,document_id)
 VALUES(current_tenant(),current_tenant(),current_tenant());
INSERT INTO revisions(tenant_id,invoice_id,revision,author,total_inr)
 VALUES(current_tenant(),current_tenant(),1,current_member(),4500000),
       (current_tenant(),current_tenant(),2,current_member(),5000000);
UPDATE invoices SET current_revision=2,version=2 WHERE version=1;
SET CONSTRAINTS ALL IMMEDIATE;
SELECT pg_temp.ensure((SELECT count(*) FROM revisions)=2
 AND (SELECT total_inr FROM revisions WHERE revision=1)=4500000
 AND (SELECT current_revision FROM invoices)=2,'correction preserves original revision');
SELECT pg_temp.denied('UPDATE invoices SET current_revision=3','23503','missing revision');
WITH stale AS (UPDATE invoices SET version=3 WHERE version=1 RETURNING 1)
 SELECT pg_temp.ensure(NOT EXISTS(SELECT FROM stale),'optimistic version conflict');
DO $$
BEGIN
    BEGIN
        UPDATE invoices SET state='review',version=3;
        INSERT INTO jobs(tenant_id,invoice_id,revision,actor,expected_version,kind,dedup_key)
          VALUES(current_tenant(),current_tenant(),2,current_member(),3,'match','test');
        INSERT INTO events VALUES(current_tenant(),current_tenant(),3,2,current_member(),
          now(),gen_random_uuid(),'received','review','');
        RAISE EXCEPTION 'Expected invalid audit reason to fail';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
END $$;
SELECT pg_temp.ensure((SELECT version FROM invoices)=2 AND NOT EXISTS(SELECT FROM jobs),
 'failed audit insert rolls back state and job');
SELECT pg_temp.ensure((SELECT count(*) FROM documents)=1,'same digest allowed across tenants');
ROLLBACK;
SELECT pg_temp.ensure(current_member() IS NULL,'rollback clears context');
SET ROLE pq_auditor;
BEGIN;
SET LOCAL pq.tenant='00000000-0000-0000-0000-000000000001';
SET LOCAL pq.issuer='test';
SET LOCAL pq.subject='audit';
SELECT pg_temp.ensure((SELECT count(*) FROM events)=1,'auditor sees scoped history');
SELECT pg_temp.denied('UPDATE invoices SET state=''review''','42501','auditor read only');
SELECT pg_temp.denied('SELECT * FROM documents','42501','auditor cannot read file metadata');
COMMIT;
RESET ROLE;
SELECT pg_temp.ensure(NOT EXISTS(SELECT FROM pg_class WHERE relnamespace='pq'::regnamespace
 AND relkind='r' AND NOT (relrowsecurity AND relforcerowsecurity)), 'forced RLS on every table');
