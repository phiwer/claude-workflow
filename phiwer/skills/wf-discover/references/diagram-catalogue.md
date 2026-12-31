# Diagram catalogue

The single source of diagram conventions for `/wf-discover`, and for the C4 diagrams of `/wf-design`. The `diagrammer` agent reads the
entry for the kind it was asked to draw and the shared style below, so that every diagram of a
discovery reads as one set. A product manager must be able to follow the product-layer diagrams
without knowing the code.

## Kinds

Grouped by audience. `Kind` is the file-name `kind`: files are named
`{YYYY-MM-DD}-{kind}[-{topic}].{ext}`. `sequence` and `state` always carry a topic or entity
(`{date}-sequence-{topic}`, `{date}-state-{entity}`); other kinds get a `-{topic}` suffix only
when the kind is drawn more than once in a discovery.

| Layer | Kind | Language | Shows |
|---|---|---|---|
| Product | `workflow` (**required**) | Mermaid flowchart | the user/business workflow today and proposed, side by side or as two subgraphs; changed steps highlighted |
| Product | `system-context` | Mermaid flowchart | actors and external systems around the product, what crosses the boundary |
| Product | `scope` | Mermaid mindmap or flowchart | capabilities in and out of scope |
| Product | `task-plan` | Mermaid flowchart (or gantt) | proposed tasks, their dependencies and phasing; drawn when there are 3+ tasks |
| Interaction | `sequence-<topic>` | Mermaid sequenceDiagram | who calls whom, in what order, for one scenario, including the main failure path |
| Interaction | `state-<entity>` | Mermaid stateDiagram | lifecycle of a key entity when the feature adds or changes states |
| Engineering | `system-map` (**required**) | Mermaid flowchart; Graphviz when more than ~15 nodes | services/modules involved, coloured new / changed / unchanged, with dependencies |
| Engineering | `data-flow` | Mermaid flowchart | where data originates, is transformed and stored |
| C4, only for `/wf-design` | `c4-context` | Mermaid flowchart | C1: the system as one box, its users and the systems around it |
| C4, only for `/wf-design` | `c4-container` | Mermaid flowchart | C2: the applications, services and stores inside the system |
| C4, only for `/wf-design` | `c4-component` | Mermaid flowchart | C3: the components inside one container |

The C4 kinds take their file names from the brief, without a date.

The language is set by the session in the brief (`Language: mermaid | graphviz`). The
diagrammer derives the extension from it (`mermaid` → `.mmd`, `graphviz` → `.dot`) and never
switches language itself.

## Shared style

Every diagram follows these rules.

### Colour code

Identical across all diagrams:

| Class | Meaning | Fill | Stroke |
|---|---|---|---|
| `new` | added by the feature | `#d4f4dd` (green) | `#2e7d32` |
| `changed` | exists, behaves differently | `#ffe9b3` (amber) | `#b26a00` |
| `unchanged` | exists, shown for context | `#eeeeee` (grey) | `#777777` |
| `removed` | goes away | `#ffffff` | `#c62828`, dashed |

Mermaid (flowchart and stateDiagram), copy these lines verbatim and define only the classes
the diagram uses:

```
classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
classDef unchanged fill:#eeeeee,stroke:#777777,color:#000
classDef removed fill:#ffffff,stroke:#c62828,stroke-dasharray:5 5,color:#000
```

Apply with `A:::new` on the node or `class A,B changed`. In a `stateDiagram-v2` use
`class StateName new` (the `:::` shorthand is not reliable there).

Graphviz, the matching attributes:

```
node [shape=box, fontname="Helvetica"];
edge [fontname="Helvetica"];
// new
X [style=filled, fillcolor="#d4f4dd", color="#2e7d32"];
// changed
X [style=filled, fillcolor="#ffe9b3", color="#b26a00"];
// unchanged
X [style=filled, fillcolor="#eeeeee", color="#777777"];
// removed
X [style="filled,dashed", fillcolor="#ffffff", color="#c62828"];
```

Diagram types without node classes (`sequenceDiagram`, `mindmap`, `gantt`) mark new or changed
parts differently: in a sequence diagram wrap new interactions in
`rect rgb(212, 244, 221)` (new) or `rect rgb(255, 233, 179)` (changed) blocks; in a mindmap
write "(new)" / "(changed)" in the label; in a gantt use plain task names and rely on the caption.

### Labels

- Product-layer diagrams use plain-language labels: no class, file or table names, no
  abbreviations a product person would not know.
- Engineering diagrams may use module or service names, and add a file path in the node label
  only where it helps.
- Edge labels are short verbs or nouns ("sends invoice", "order data"), not sentences.

### Size

At most ~15 nodes per diagram. If it needs more, split it by topic (two diagrams with
`-{topic}` suffixes) rather than shrinking text. Exception: a `system-map` with more than ~15
nodes may be drawn in Graphviz, whose layout copes better with density, when the brief says so.

### Title

Every diagram has a title. Mermaid: front matter at the very top of the file:

```
---
title: Ordering, today and proposed
---
```

Graphviz: `label="..."; labelloc=t; fontsize=18;` at graph level.

### Legend

Every diagram that uses the colour code has a legend with one node per colour class actually
used, and nothing else. Mermaid: a compact `subgraph Legend`. Three rules, each needed for a
compact result with mmdc:

- Chain the legend nodes with invisible links (`~~~`); unlinked nodes are otherwise stacked in a
  tall, loose block.
- Tie the legend to the diagram with one invisible link to its first node or subgraph
  (`Legend ~~~ X`), so it sits at the start of the flow instead of floating.
- Run the legend across the flow: in a `flowchart TB` use `direction LR` (a row above the
  diagram); in a `flowchart LR` use `direction TB` (a column at its left). A row legend in an
  LR chart widens the image a lot.

```
subgraph Legend
  direction LR
  L1[New]:::new
  L2[Changed]:::changed
  L3[Unchanged]:::unchanged
  L1 ~~~ L2 ~~~ L3
end
Legend ~~~ FirstNodeOrSubgraph
```

Graphviz: a `subgraph cluster_legend` with `rank=same` and invisible edges between its nodes to
keep them in one row.

If the layout still pushes the legend into a large, loosely placed block (you see this in the
PNG), drop it from the diagram and report a one-line legend for the doc caption instead (for
example "Green: new · Amber: changed · Grey: unchanged").

## Rendering

### Detection

```
command -v mmdc   # Mermaid CLI, from: npm install -g @mermaid-js/mermaid-cli
command -v dot    # Graphviz
```

### Commands

Mermaid:

```
mmdc -i X.mmd -o X.svg -b white
mmdc -i X.mmd -o X.png -b white -s 2
```

If `mmdc` fails with a Chromium sandbox error (for example "No usable sandbox" or
"Running as root without --no-sandbox"), retry with a puppeteer config in a temp file and delete
it afterwards:

```
PCFG=$(mktemp)
printf '{"args":["--no-sandbox"]}' > "$PCFG"
mmdc -p "$PCFG" -i X.mmd -o X.svg -b white
mmdc -p "$PCFG" -i X.mmd -o X.png -b white -s 2
rm -f "$PCFG"
```

Graphviz:

```
dot -Tsvg X.dot -o X.svg
dot -Tpng -Gdpi=150 X.dot -o X.png
```

### Fallback rules

- Mermaid-only kinds (`sequence`, `state`, `scope` as mindmap, `task-plan` as gantt) cannot
  fall back to Graphviz.
- A `system-map` is written in Mermaid whenever `dot` is missing (with more than ~15 nodes it is
  split by topic instead) and in Graphviz when only `dot` is present.
- With no renderer at all, every diagram is written in Mermaid, so the doc can always embed a
  `mermaid` block.
- A Mermaid diagram on a machine with only `dot`: write the `.mmd` and report NOT_RENDERED.
- Never fall back to `npx @mermaid-js/mermaid-cli` (it downloads Chromium) or to hand-written
  SVG.

## Examples per kind

Each example is complete and renders with the commands above. Use it as a starting shape, not
as content.

### `workflow` (required, product)

When: always. Shows how the user's or business's workflow runs today and how it runs with the
feature, as two subgraphs. Steps that change are `changed`, steps that appear are `new`, steps
that go away are `removed`; the rest `unchanged`. Plain language only. With `flowchart TB` and
no link between the two subgraphs, they sit side by side under the legend.

```mermaid
---
title: Refund request, today and proposed
---
flowchart TB
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000
  classDef removed fill:#ffffff,stroke:#c62828,stroke-dasharray:5 5,color:#000

  subgraph Today
    direction TB
    T1[Customer emails support]:::unchanged --> T2[Agent checks order by hand]:::removed
    T2 --> T3[Agent issues refund]:::unchanged
  end

  subgraph Proposed
    direction TB
    P1[Customer clicks Request refund]:::new --> P2[System checks eligibility]:::new
    P2 -->|eligible| P3[Refund issued automatically]:::changed
    P2 -->|not eligible| P4[Agent reviews]:::unchanged
  end

  subgraph Legend
    direction LR
    L1[New]:::new
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L4[Removed]:::removed
    L1 ~~~ L2 ~~~ L3 ~~~ L4
  end
  Legend ~~~ Today
  Legend ~~~ Proposed
```

### `system-context` (product)

When: the feature involves several actors or external systems, or it is unclear what crosses
the product's boundary. Shows people and outside systems around the product as one box, and
what flows between them. Plain language only.

```mermaid
---
title: Who and what the refund feature touches
---
flowchart LR
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Customer([Customer]):::unchanged
  Agent([Support agent]):::unchanged
  Shop[Our shop]:::unchanged
  Payments[Payment provider]:::unchanged
  Mail[Email service]:::new

  Customer -->|refund request| Shop
  Agent -->|review decision| Shop
  Shop -->|refund order| Payments
  Shop -->|status updates| Mail
  Mail -->|emails| Customer

  subgraph Legend
    direction TB
    L1[New]:::new
    L2[Unchanged]:::unchanged
    L1 ~~~ L2
  end
  Legend ~~~ Customer
```

### `scope` (product)

When: what is in and out is contested or easy to misread. A flowchart with two subgraphs
(shown here) supports the colour code; a `mindmap` is fine for a quick sketch but has no colour
classes (write "(new)" in labels instead).

```mermaid
---
title: Refunds, in and out of scope
---
flowchart TB
  subgraph In scope
    direction LR
    I1[Self-service refund request]
    I2[Automatic eligibility check]
    I3[Status emails]
  end
  subgraph Out of scope
    direction LR
    O1[Partial refunds]
    O2[Refunds to a different card]
  end
```

### `task-plan` (product)

When: 3 or more proposed tasks. Shows each task as a node (ID if known, then a short title),
edges for "must come before", and phases as subgraphs. All tasks are `new` work, so the legend is
usually omitted; use the colour code only if some tasks change existing work.

```mermaid
---
title: Refund feature, proposed tasks
---
flowchart LR
  subgraph Phase 1
    direction TB
    A[Eligibility rules]
    B[Refund request form]
  end
  subgraph Phase 2
    direction TB
    C[Automatic refund]
    D[Status emails]
  end
  A --> C
  B --> C
  C --> D
```

A `gantt` is acceptable when the user cares about timing rather than dependencies.

### `sequence-<topic>` (interaction)

When: the order of calls between people or systems matters for one scenario. One scenario per
diagram, including its main failure path (`alt` / `else`). New interactions in a green `rect`,
changed ones in an amber `rect`.

```mermaid
---
title: Refund request, happy path and rejection
---
sequenceDiagram
  actor C as Customer
  participant S as Shop
  participant P as Payment provider
  C->>S: Request refund
  rect rgb(212, 244, 221)
    S->>S: Check eligibility
    alt eligible
      S->>P: Refund payment
      P-->>S: Refunded
      S-->>C: Refund confirmed
    else not eligible
      S-->>C: Sent to an agent for review
    end
  end
```

The legend for a sequence diagram goes in the doc caption ("Green block: new").

### `state-<entity>` (interaction)

When: the feature adds states to a key entity or changes its transitions. One entity per
diagram.

```mermaid
---
title: Order states with refunds
---
stateDiagram-v2
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  [*] --> Paid
  Paid --> Shipped
  Shipped --> Delivered
  Delivered --> RefundRequested: customer asks
  RefundRequested --> Refunded: eligible
  RefundRequested --> InReview: not eligible
  InReview --> Refunded: agent approves
  InReview --> Delivered: agent rejects
  Refunded --> [*]

  class Paid, Shipped, Delivered unchanged
  class RefundRequested, Refunded, InReview new
```

A state diagram has no legend subgraph; put the legend in the doc caption.

### `system-map` (required, engineering)

When: always. Shows the services or modules involved and their dependencies, coloured new /
changed / unchanged. Module names are fine; add a file path in a label only where it helps.

Mermaid (up to ~15 nodes):

```mermaid
---
title: Modules involved in refunds
---
flowchart LR
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef changed fill:#ffe9b3,stroke:#b26a00,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  UI[web/orders page]:::changed --> API[orders-api]:::changed
  API --> Refunds[refunds module]:::new
  Refunds --> Rules[eligibility rules]:::new
  Refunds --> Pay[payments client]:::unchanged
  Refunds --> Notify[notifications]:::changed
  API --> DB[(orders DB)]:::unchanged
  Refunds --> DB

  subgraph Legend
    direction TB
    L1[New]:::new
    L2[Changed]:::changed
    L3[Unchanged]:::unchanged
    L1 ~~~ L2 ~~~ L3
  end
  Legend ~~~ UI
```

Graphviz (more than ~15 nodes, or only `dot` available):

```dot
digraph system_map {
  label="Modules involved in refunds"; labelloc=t; fontsize=18; fontname="Helvetica";
  rankdir=LR;
  node [shape=box, fontname="Helvetica"];
  edge [fontname="Helvetica"];

  ui      [label="web/orders page",   style=filled, fillcolor="#ffe9b3", color="#b26a00"];
  api     [label="orders-api",        style=filled, fillcolor="#ffe9b3", color="#b26a00"];
  refunds [label="refunds module",    style=filled, fillcolor="#d4f4dd", color="#2e7d32"];
  rules   [label="eligibility rules", style=filled, fillcolor="#d4f4dd", color="#2e7d32"];
  pay     [label="payments client",   style=filled, fillcolor="#eeeeee", color="#777777"];
  legacy  [label="manual refund tool", style="filled,dashed", fillcolor="#ffffff", color="#c62828"];
  db      [label="orders DB", shape=cylinder, style=filled, fillcolor="#eeeeee", color="#777777"];

  ui -> api; api -> refunds; refunds -> rules; refunds -> pay; api -> db; refunds -> db;
  legacy -> pay [style=dashed, color="#c62828"];

  subgraph cluster_legend {
    label="Legend"; fontsize=12; style=rounded; color="#999999";
    rank=same;
    l_new [label="New",       style=filled, fillcolor="#d4f4dd", color="#2e7d32"];
    l_chg [label="Changed",   style=filled, fillcolor="#ffe9b3", color="#b26a00"];
    l_unc [label="Unchanged", style=filled, fillcolor="#eeeeee", color="#777777"];
    l_rem [label="Removed",   style="filled,dashed", fillcolor="#ffffff", color="#c62828"];
    l_new -> l_chg -> l_unc -> l_rem [style=invis];
  }
}
```

### `data-flow` (engineering)

When: the feature creates, transforms or moves data in a way that matters (privacy, storage,
consistency). Shows where data originates, each transformation, and where it is stored. Stores as
`[( )]` cylinders, edge labels name the data.

```mermaid
---
title: Refund data flow
---
flowchart LR
  classDef new fill:#d4f4dd,stroke:#2e7d32,color:#000
  classDef unchanged fill:#eeeeee,stroke:#777777,color:#000

  Form[Refund form]:::new -->|order id, reason| API[orders-api]:::unchanged
  API -->|refund request| Rules[eligibility rules]:::new
  Rules -->|decision| RDB[(refunds table)]:::new
  API -->|order lookup| ODB[(orders DB)]:::unchanged
  RDB -->|approved refunds| Pay[payments client]:::unchanged

  subgraph Legend
    direction TB
    L1[New]:::new
    L2[Unchanged]:::unchanged
    L1 ~~~ L2
  end
  Legend ~~~ Form
```

### C4 kinds (`c4-context`, `c4-container`, `c4-component`)

Drawn as flowcharts, not with Mermaid's own C4 diagram types, whose layout is experimental and which
don't take the colour code. Rules for all three:

- **A box** has three lines: the name in bold, the type with the technology in square brackets
  (`[Person]`, `[System]`, `[External system]`, `[Container: Spring Boot]`, `[Component: aggregate
  root]`), and what it does in a few words. A person has rounded ends `([ ])`, a store is a cylinder
  `[( )]`. Keep each line short, or the box gets too wide.
- **An arrow** says what it carries, and how when that matters ("order placed, over NATS"). It points
  from the one that starts the interaction.
- **The boundary** of the level above is a subgraph: the system in C2, the container in C3. What is
  outside the boundary stands outside the subgraph.
- **One level per diagram.** No component in a C2, no database table in a C1.
- The title starts with the level: "C2 Containers: refunds".

C1, `c4-context`:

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

C2, `c4-container`:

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

C3, `c4-component`, one per container that changes:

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
