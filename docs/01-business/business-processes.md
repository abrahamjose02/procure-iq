# Business processes
S2P: sourcing → supplier assessment → contract → requisition → budget/approval → PO → receipt → invoice → matching → exception resolution → authorization → ERP posting/payment.
P2P starts at requisition. MVP starts at invoice intake with existing PO and receipt records.
```mermaid
flowchart TD
 A[Invoice intake] --> B[Extract and validate]
 B --> C{Match PO and receipt?}
 C -->|No| D[Human review]
 D --> B
 C -->|Yes| E[Authorized approval]
 E --> F[Simulated ERP posting]
```
Rejected, failed and cancelled paths must be designed separately. Posting is not equivalent to settlement.

---

