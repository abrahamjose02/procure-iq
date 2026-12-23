SET ROLE pq_app;
SET search_path = pq, pg_catalog;
BEGIN;
SET LOCAL pq.tenant='00000000-0000-0000-0000-000000000001';
SET LOCAL pq.issuer='test';
SET LOCAL pq.subject='A';
INSERT INTO order_lines VALUES(current_tenant(),'Apex','PO1','L1');
DO $$
DECLARE
    candidate integer;
    id uuid;
BEGIN
    FOREACH candidate IN ARRAY ARRAY[60,40] LOOP
        id := gen_random_uuid();
        INSERT INTO documents(tenant_id,document_id,uploaded_by,object_version,sha256)
          VALUES(current_tenant(),id,current_member(),'v1',sha256(candidate::text::bytea));
        INSERT INTO invoices(tenant_id,invoice_id,document_id)
          VALUES(current_tenant(),id,id);
        INSERT INTO revisions(tenant_id,invoice_id,revision,author)
          VALUES(current_tenant(),id,1,current_member());
        INSERT INTO lines VALUES(current_tenant(),id,1,1,'Laptop',candidate,50000);
    END LOOP;
END $$;
COMMIT;
