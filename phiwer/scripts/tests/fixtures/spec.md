---
title: Request a refund from the order page
ticket: SHOP-12
status: draft
superseded-by:
tier: medium
implementer: opus
implementer_effort: medium
bounded-context: orders
---

# Request a refund from the order page

## Intent
- **Who and what:** Customers who want a refund have to email support. An agent checks the order by hand,
  which takes two days on average.
- **Why now:** Refund emails doubled this autumn, and support cannot keep up.
- **Outcome:** A customer gets a refund within minutes. We see it in the number of refund emails, which
  should fall by half within a month.

## Decision
The order page posts to a new endpoint. `RequestRefund` loads the order, creates a `Refund` and stores it with
an outbox row in one transaction. The outbox worker then calls `PaymentPort` and marks the refund as paid.

- **Placement:** new aggregate root `Refund` in the package `orders.refund`
- **Responsibility:** `Refund` decides whether an order may be refunded and tracks the refund until it is paid.
- **Because:** it has its own lifecycle, which goes on after the order is closed.
- **Downside:** a refund is paid a little later than it is asked for, so the customer first sees "requested".
- **Public interfaces:** the orders API gets an endpoint to ask for a refund. Nothing that exists changes.
- **Expected sizes:** refunds: about 200 a day, 100 000 after two years, always read by order id.
- **Decided by:** Philip, 2026-12-31

### Alternatives
- Extend `Order`: lost because it would get a second reason to change, and every order would load its refunds.
- Call the provider inside the request: lost because a timeout leaves us not knowing whether it was refunded.

### Assumptions
- A1: One refund for each order is enough. If wrong: `Refund` needs an amount left to refund.

### C1 System context
No change at this level but what the shop can do.

```mermaid
---
title: "C1 System context: refunds"
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Customer(["<b>Customer</b><br/>[Person]<br/>Asks for a refund"]):::unchanged
  Shop["<b>Shop</b><br/>[System]<br/>Sells and refunds orders"]:::changed
  Pay["<b>Payment provider</b><br/>[External system]<br/>Moves the money"]:::unchanged

  Customer -->|refund request| Shop
  Shop -->|refund order| Pay

  subgraph Legend
    direction LR
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L2 ~~~ L3
  end
  Legend ~~~ Customer
```

### C2 Containers
The web app and the orders service change.

```mermaid
---
title: "C2 Containers: refunds"
---
flowchart TB
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Customer(["<b>Customer</b><br/>[Person]"]):::unchanged
  subgraph Shop["Shop [System]"]
    Web["<b>Web app</b><br/>[Container: React]<br/>Order pages"]:::changed
    Orders["<b>Orders service</b><br/>[Container: Spring Boot]<br/>Orders and refunds"]:::changed
    DB[("<b>Orders database</b><br/>[Container: PostgreSQL]")]:::changed
  end
  Pay["<b>Payment provider</b><br/>[External system]"]:::unchanged

  Customer -->|asks for a refund| Web
  Web -->|"POST /refunds"| Orders
  Orders -->|orders, refunds| DB
  Orders -->|refund order| Pay

  subgraph Legend
    direction LR
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L2 ~~~ L3
  end
  Legend ~~~ Customer
```

### C3 Components
The orders service gets the refund aggregate.

```mermaid
---
title: "C3 Components: orders service"
---
flowchart TB
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Web["<b>Web app</b><br/>[Container: React]"]:::changed
  subgraph Orders["Orders service [Container: Spring Boot]"]
    Api["<b>RefundController</b><br/>[Component: REST adapter]"]:::new
    App["<b>RequestRefund</b><br/>[Component: application service]<br/>One refund per transaction"]:::new
    Refund["<b>Refund</b><br/>[Component: aggregate root]<br/>Refund rules and states"]:::new
    Order["<b>Order</b><br/>[Component: aggregate root]<br/>Paid amount"]:::unchanged
    Port["<b>PaymentPort</b><br/>[Component: port]"]:::changed
  end
  Pay["<b>Payment provider</b><br/>[External system]"]:::unchanged

  Web -->|"POST /refunds"| Api
  Api --> App
  App -->|creates| Refund
  App -->|reads the paid amount| Order
  App -->|refund order| Port
  Port -->|through the payment adapter| Pay

  subgraph Legend
    direction LR
    L1[New]:::new
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L1 ~~~ L2 ~~~ L3
  end
  Legend ~~~ Web
```

## Acceptance criteria
- AC1: When a customer asks for a refund of a paid order, the endpoint shall return 202 and store a refund in
  state `REQUESTED`. Test: `RequestRefundTest`
- AC2: When the order has a refund already, the endpoint shall return 409 and store nothing. Test:
  `RequestRefundTest`
- AC3: When the provider answers with an error, the refund stays `REQUESTED` and is retried with the same
  refund id. Test: `RefundOutboxTest`
- AC4 (manual): the button on the order page of a paid order asks for confirmation before it sends.
- Default: any other order state returns 409 and changes nothing.
- Unchanged: the order page of an order that is not paid.

## Scope
- **Out of scope:** partial refunds, and refunds to another card.
- **Stop if:** `Order` has to change in any way.

## Interfaces and details
Discovery: none. Earlier specs: `SHOP-7` (`docs/specs/shop/shop-7-payment-port.md`): changed: `PaymentPort`
gets a refund operation.

`OrderController` serves the order page. `Order` knows the paid amount. Refunds are made today by an agent in
the payment provider's own screens, so our system has no record of them.

### Domain model
- **Aggregate:** `Refund`: states `REQUESTED` to `PAID` or `REJECTED`; identity from us; refers by id to `Order`
- **Invariants:** I1: an order has at most one refund that is not rejected.
- **Redelivery and order:** the refund id is the idempotency key towards the provider; order not assumed.

### Interfaces
- `POST /orders/{id}/refunds` in `openapi/orders.yaml`. Returns 202 with `{"refundId": "r-1", "state": "REQUESTED"}`,
  or 409 with `{"code": "ALREADY_REFUNDED"}`.
- `PaymentPort.refund(PaymentId, RefundId)`

## Chunks
- **Impact:** `PaymentPort` is implemented by `PaymentClient` and `FakePaymentPort`: both in chunk 1.

| Chunk | File | Change | For |
|-------|------|--------|-----|
| 1 | `orders/src/main/java/orders/refund/Refund.java`, `orders/src/main/java/orders/refund/RequestRefund.java`, `orders/src/test/java/orders/refund/RequestRefundTest.java` | The aggregate and its use case | AC1, AC2 |
| 1 | `orders/src/main/java/orders/payment/PaymentPort.java`, `orders/src/main/java/orders/payment/PaymentClient.java`, `orders/src/test/java/orders/payment/FakePaymentPort.java` | The refund operation. May change existing tests | AC3 |
| 2 | `orders/src/main/java/orders/refund/RefundOutbox.java`, `orders/src/test/java/orders/refund/RefundOutboxTest.java` | Sends requested refunds | AC3 |
| 3 | `web/src/orders/RefundButton.tsx`, `web/src/orders/RefundButton.test.tsx` | The button with its confirmation | AC4 |

Chunk notes: 2 needs 1. 3 can run in parallel with 2.

### Chunk progress
- [ ] Chunk 1: Refund aggregate and port
- [ ] Chunk 2: Outbox worker
- [ ] Chunk 3: Button

## Gates
- [x] 1. Problem stated and agreed
- [x] 2. Assumptions challenged
- [x] 3. First design proposed by Claude, argued to a choice
- [x] 4. Alternatives recorded
- [x] 5. File-level plan and acceptance criteria, spec check passes
- [x] 6. Goldfish clean (large: critic clean too)
- [x] 7. Architecture decision made by the user

## As-built
