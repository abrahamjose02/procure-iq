-- Both transactions have evidence for 80 units and no earlier ERP billing.
SET ROLE pq_app;
SET search_path = pq, pg_catalog;
BEGIN ISOLATION LEVEL READ COMMITTED;
SET LOCAL pq.tenant='00000000-0000-0000-0000-000000000001';
SET LOCAL pq.issuer='test';
SET LOCAL pq.subject='A';
SELECT po_line FROM order_lines
 WHERE tenant_id=current_tenant() AND company='Apex' AND po='PO1' AND po_line='L1'
 FOR UPDATE;
-- Increase overlap. The next statement obtains a fresh snapshot after the lock.
SELECT pg_sleep(0.3);
INSERT INTO allocations
SELECT tenant_id,invoice_id,revision,line_no,'Apex','PO1','L1',quantity,'reserved'
FROM lines WHERE quantity=:candidate AND quantity <= 80 - (
    SELECT coalesce(sum(quantity),0) FROM allocations
    WHERE tenant_id=current_tenant() AND company='Apex' AND po='PO1' AND po_line='L1'
      AND state <> 'released'
);
COMMIT;
