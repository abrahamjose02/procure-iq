# ADR-002 — Application topology and technology choices

**Proposed for review.** Applies to the accounts payable MVP. [ADR-001](ADR-001-system-boundaries.md) defines ERP ownership. The [HLD](../high-level-design.md) describes how these choices work together.

## Decision drivers

One invoice decision touches evidence, permissions, approval, audit and posting uniqueness. A single transaction should protect these changes. PDF processing has a different failure profile and must survive web request timeouts. Contributors should be able to demonstrate the workflow without running an ERP or paying for inference.

## Proposed design

| Boundary | Choice | Reason and cost |
| --- | --- | --- |
| Browser application | Next.js and TypeScript, same origin as the API | Typed review screens and a generated OpenAPI client. Adds a JavaScript build. Keep financial rules in the API. |
| Application | Python, FastAPI, SQLAlchemy and Alembic | One domain package shared by API and worker. Python can reuse the spike's test cases and decimal validation patterns. Requires a deliberate migration away from single-case scripts. |
| Work execution | Separate Python worker process, PostgreSQL job table | Write jobs with invoice changes in one transaction. Leases, retries and queue maintenance become application responsibilities. |
| Durable storage | PostgreSQL and private S3-compatible object storage | Relational constraints protect workflow history. PDFs use independent object versions and lifecycle rules. Recovery must reconcile both stores. |
| Identity | External OpenID Connect provider, server-side sessions | Central identity lifecycle. ProcureIQ still owns memberships, delegated limits and conflict checks. Local development needs a test issuer. |
| Inference | Replaceable extraction interface with deterministic fixtures and an opt-in model adapter | Enables offline evaluation. Model changes require a new evaluation run. |

## Alternatives and decision gates

The [solution proposal](../../03-solution-design/solution-proposal.md) considered a Node.js API, Python AI service and Redis/BullMQ. That design could suit separate platform and ML teams. For this slice it introduces another service contract and coordination between the database and broker. A transactional job table avoids that failure mode. The API and worker can still scale independently.

A single web process with in-memory background tasks would be cheaper to start but would lose pending work on restart. Microservices would distribute authorization and make atomic audit writes harder. The existing SQLite CLI remains the offline reference for the demo.

Before acceptance, build one vertical slice with two test tenants. Verify that a failed transaction leaves neither an orphan job nor an unaudited transition, a killed worker can resume safely, and concurrent invoices cannot reserve the same receipt quantity. Load-test the burst described in the HLD alongside interactive reads.

Revisit a broker if queue contention breaches the interactive latency budget after indexing and worker tuning. Revisit a separate extraction service if GPU scheduling, dependency isolation or independent releases require it. A future broker would consume committed outbox events and retain idempotent handlers.
