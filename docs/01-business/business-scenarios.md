# Business scenarios
BS-001: 100 laptops; approved suppliers A ₹50,000 each, 5 days, 3-year warranty; B ₹47,000, 10 days, 2-year warranty; unapproved C ₹45,000, 30 days, 1-year warranty. Budget ₹50 lakh, delivery within 15 days, minimum 2-year warranty. A/B eligible; B cheaper, A faster and longer warranty; selection depends on weighted criteria.
BS-002: PO 100 laptops at ₹50,000, receipt 90, invoice 100. ₹5 lakh unmatched before tax; hold for review, not automatic payment.
BS-003: Same invoice uploaded twice; detect exact and business-key duplicates, review ambiguous matches.
BS-004: Partial deliveries and multiple invoices; track cumulative accepted and billed quantities.
BS-005: Multiple POs, currency mismatch, tax rounding, discounts and credit notes; route unsupported cases to review.
BS-006: Concurrent approvals, changed invoice after approval, worker crash, ERP timeout; enforce version checks, idempotency and reconciliation.
BS-007: Malicious document instructions, hallucinated fields, cross-tenant requests; treat documents as untrusted, validate and enforce access.
BS-008: Supplier bank change; independently verify, no automated change.

---

