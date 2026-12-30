# Guardrail catalogue

Date: 2026-12-29
Status: exploring

Generic guardrails for a software factory, for services built with hexagonal architecture and domain-driven design.
A project selects the packs that fit it and supplies a **profile**: its package names, annotations and naming patterns.
No rule contains a project's name. Below each table, every rule has a bad and a good example from an invented web shop.

There are three kinds, in order of preference:

1. **Software**: the factory does the step itself, so it cannot be done wrong. 10 entries.
2. **Deterministic guardrail**: ArchUnit, PMD or a script. Same code, same verdict. 83 rules.
3. **LLM guardrail**: one question that needs judgement, asked in isolation and measured with its own evals. 19 rules.

A rule belongs in the highest kind that can express it. An LLM guardrail that a pattern turns out to predict should
become a deterministic one.

## Selecting guardrails

| Pack | Select it when the project | Rules |
|---|---|---|
| `hexagonal` | separates domain, application and adapters | 19 |
| `aggregates` | saves aggregates through repositories | 12 |
| `domain` | models entities, identifiers and value objects | 18 |
| `errors` | wants the application layer to be the boundary for failures | 9 |
| `events` | publishes domain events to registered handlers | 5 |
| `spring-jpa` | uses Spring and JPA | 11 |
| `api` | has endpoints, with REST interfaces generated from a contract | 2 |
| `java` | is written in Java | 3 |
| `tests-db` | mocks in tests, or has versioned database migrations | 4 |
| `judgement` | wants LLM guardrails; every rule can be selected on its own | 19 |

Each selected rule then gets one of three states in the project:

- **on**: no breaches today, or they are fixed first.
- **ratchet**: today's breaches are recorded, new ones fail, and the record may only shrink.
- **off**: with a reason, so that nobody has to ask again.

The ideas in `hexagonal`, `errors`, `aggregates`, `domain`, `events` and `judgement` do not depend on a language. The checks here are for the
JVM; another language needs its own implementation of the same rule IDs.

## The profile

The profile is a properties file; `assets/generic/sample-profile.properties` is a complete example. A rule whose
setting is missing is reported as skipped and never silently passes. The tables name the main settings each rule needs.

Some rules only make sense once the project has made a choice. The profile records it:

| Choice | Setting | Rule |
|---|---|---|
| Are application exceptions checked or unchecked? | `application.exception.kind` | APP-5 |
| Are domain exceptions checked or unchecked? | `domain.exception.kind` | EXC-6 |
| Which infrastructure may the application use, for example tracing helpers? | `infrastructure.shared` | LAY-3 |
| Which adapters drive the application: schedulers, startup, event polling? | `infrastructure.driving` | LAY-6, ADP-1 |
| Do entities share a base class or a database schema? | `entity.base`, `entity.schema` | DOM-1 |
| May the domain log? | leave out `logger.types` if yes | DOM-9 |
| Which name does an adapter not get? | `adapter.forbidden.name` | ADP-2 |
| How is an aggregate root marked? | `root.annotation`, `part.annotation` | all of `aggregates` |
| Which aggregates may be written together? | `aggregate.families` | AGG-8 |

## Marking the model with jMolecules

Package and naming patterns cannot tell an aggregate root from an entity inside it. [jMolecules](https://jmolecules.org)
supplies annotations that can: `@AggregateRoot`, `@Entity`, `@Identity`, `@ValueObject`, `@Repository`, `@Factory`,
`@DomainEvent`, and `@PrimaryPort`, `@SecondaryPort`, `@PrimaryAdapter` and others for the hexagon. They have no
behaviour. With these settings the rules read them:

```
root.annotation=org.jmolecules.ddd.annotation.AggregateRoot
part.annotation=org.jmolecules.ddd.annotation.Entity
identity.annotation=org.jmolecules.ddd.annotation.Identity
```

jMolecules also ships its own ArchUnit rules. Tried on small examples, version 0.33.0 with ArchUnit 1.5.1:

| jMolecules rule | Catches | Does not catch, or gets wrong | Here |
|---|---|---|---|
| Aggregates refer by identifier or `Association` | A root held as a field or in a list | Reports a line that points back to its own order, which JPA often needs | AGG-2 allows that |
| Entities and roots have an identity | A missing `@Identity` | | DOM-22 |
| Value objects hold no entity | A direct field | A list of entities | DOM-14 catches both |
| An entity is used only in its own aggregate | Wrong use, with the interfaces | Nothing, with the annotations | AGG-12 |
| Hexagonal architecture | An adapter that uses the implementation, the other side's port or another adapter | A class without a mark | `hexagonal` works on packages |

It has no rule about repositories, collections or transactions. So take the annotations from jMolecules, and the rules
from this catalogue. Four things to know:

- **A class without a mark passes silently.** AGG-1 is therefore the first rule to switch on.
- **Use the annotations, not the interfaces.** The interfaces demand a `getId()` that returns the identifier, which
  clashes with a base class whose `getId()` returns the database key.
- **Do not take the highest version of `jmolecules-archunit`.** 1.6.0 is an old release built for ArchUnit 0.23. The
  maintained line is 0.x; the jMolecules BOM picks the right one.
- **Without marks**, the rules count an entity with its own repository as a root. AGG-1, AGG-3 and DOM-22 are then
  skipped, because the guess would make them pass by definition.

Today only the settings above are read from annotations. Repositories, factories, events and ports are still found by
name or package; the same marks could replace those patterns.

## Deterministic guardrails

### Pack `hexagonal` (ArchUnit)

| ID     | Rule                                                                           | Prevents                                                             | Settings                                     |
|--------|--------------------------------------------------------------------------------|----------------------------------------------------------------------|----------------------------------------------|
| LAY-1  | The domain depends on no outer layer                                           | Business rules that cannot be tested or reused without the framework | `domain`                                     |
| LAY-2  | The application layer does not depend on controllers                           | Use cases tied to one way of calling them                            | `application`, `controller`                  |
| LAY-3  | The application layer uses no infrastructure, except what the profile allows   | Use cases tied to a technology                                       | `infrastructure.shared`                      |
| LAY-4  | Controllers use no domain model or domain service                              | Business logic that skips the use case and its transaction           | `domain.internal`                            |
| LAY-5  | Infrastructure does not depend on controllers                                  | Two adapters that cannot change separately                           | `infrastructure`, `controller`               |
| LAY-6  | Only driving adapters call the application layer                               | A storage or client adapter that starts use cases                    | `infrastructure.driving`                     |
| LAY-7  | Generated API types stay in the controller layer                               | An API change that spreads through the code                          | `generated`                                  |
| LAY-8  | Technology types (queue, storage, HTTP client) stay in infrastructure          | A technology that cannot be replaced or faked                        | `technology.types`                           |
| LAY-9  | Message contract types stay out of domain and application                      | A partner's message format that shapes the model                     | `contract.types`                             |
| LAY-10 | There are no cycles between features                                           | Features that cannot be understood or moved alone                    | `feature.parents`                            |
| LAY-11 | The shared domain does not depend on features                                  | A shared package that drags every feature along                      | `domain.shared`                              |
| APP-1  | A use case injects no other use case                                           | Nested transactions and hidden call chains                           | `usecase.name`                               |
| APP-3  | A use case bean implements a use case interface                                | Callers that depend on the implementation                            | `usecase.name`                               |
| APP-4  | Use case signatures, including `throws`, expose only application and JDK types | Domain or library types that leak to callers                         | `usecase.name`                               |
| APP-7  | A DTO depends on no domain type and no serialization library                   | A boundary object that changes when either side does                 | `dto.name`, `serialization.types`            |
| APP-8  | A DTO is immutable                                                             | Data that changes after it crossed a boundary                        | `dto.name`                                   |
| ADP-1  | Driving adapters use no repository                                             | Reads and writes that skip the use case                              | `repository.name`                            |
| ADP-2  | An adapter is named for its technology, not `…Impl`                            | A name that tells the reader nothing                                 | `adapter.forbidden.name`                     |
| CNV-2  | A converter only converts: it uses no repository, service or use case          | Hidden queries and decisions in mapping code                         | `converter.name`, `converter.forbidden.name` |

#### Examples

**LAY-1**

```java
// Bad: a domain class builds JSON with an infrastructure helper
class Order {
    String toJson() {
        return ObjectMapperFactory.create().writeValueAsString(this);
    }
}

// Good: the adapter that needs JSON does the conversion
class QueueOrderPublisher implements OrderPublisher {
    public void publish(Order order) {
        queue.send(json.write(order));
    }
}
```

**LAY-2**

```java
// Bad: the use case takes a type from the controller package
class PlaceOrderService { void place(OrderController.Request request) {} }

// Good: the use case has its own input type, and the controller converts
class PlaceOrderService { void place(PlaceOrderDto order) {} }
```

**LAY-3**

```java
// Bad: the use case names the storage adapter
class ExportOrdersService { private final S3OrderStore store; }

// Good: it names a port, an interface owned by the domain
class ExportOrdersService { private final OrderStore store; }
```

**LAY-4**

```java
// Bad: the controller loads and changes the entity
class OrderController {
    void cancel(String id) {
        orderDomainService.find(id).cancel();
    }
}

// Good: the controller calls the use case
class OrderController {
    void cancel(String id) {
        cancelOrder.cancel(OrderIdDto.of(id));
    }
}
```

**LAY-5**

```java
// Bad: a storage adapter throws an exception from the controller package
import shop.controller.error.StorageException;
class S3OrderStore {}

// Good: the exception belongs to the port the adapter implements
import shop.domain.order.OrderStoreException;
class S3OrderStore implements OrderStore {}
```

**LAY-6**

```java
// Bad: a client adapter starts a use case
class HttpCarrierClient {
    void onReply(Reply reply) {
        markDelivered.mark(reply.orderId());
    }
}

// Good: the client returns the answer, and a scheduled job drives the use case
class HttpCarrierClient implements Carrier {
    public DeliveryStatus status(OrderId id) {
        return ask(id);
    }
}
class DeliveryJob {
    @Scheduled(fixedDelay = 60_000) void run() {
        updateDeliveries.updateNext();
    }
}
```

**LAY-7**

```java
// Bad: the use case returns a type generated from the API contract
interface FindOrderUseCase { shop.api.OrderResponse find(OrderIdDto id); }

// Good: the use case returns its own type, and the controller converts it
interface FindOrderUseCase { OrderDto find(OrderIdDto id); }
```

**LAY-8**

```java
// Bad: the use case knows that orders are fetched over HTTP
class ImportOrdersService { private final WebClient webClient; }

// Good: only the adapter knows
class ImportOrdersService { private final OrderSource source; }
class HttpOrderSource implements OrderSource { private final WebClient webClient; }
```

**LAY-9**

```java
// Bad: the partner's message is an argument in the domain
class Shipment { void update(partner.contract.ShipmentMessage message) {} }

// Good: the adapter translates the message first
class Shipment { void arrived(Instant at) {} }
```

**LAY-10**

```java
// Bad: order uses invoice, and invoice uses order
class Order { Invoice invoice; }
class Invoice { Order order; }

// Good: the dependency goes one way
class Order {}
class Invoice { OrderId orderId; }
```

**LAY-11**

```java
// Bad: a class in the shared package knows one feature
package shop.domain.shared;
class Money {
    static Money totalOf(shop.domain.order.Order order) {
        return order.total();
    }
}

// Good: the shared class knows only itself, and the feature uses it
package shop.domain.shared;
class Money {
    Money plus(Money other) {
        return new Money(amount.add(other.amount));
    }
}
```

**APP-1**

```java
// Bad: one use case calls another
class PlaceOrderService implements PlaceOrderUseCase {
    private final SendInvoiceUseCase sendInvoice;
}

// Good: both share a domain service, or the second reacts to an event
class PlaceOrderService implements PlaceOrderUseCase { private final InvoiceFactory invoices; }
```

**APP-3**

```java
// Bad: callers must depend on the implementation
@Service class CancelOrderService {}

// Good
@Service class CancelOrderService implements CancelOrderUseCase {}
```

**APP-4**

```java
// Bad: the caller receives an entity and a library's exception
interface FindOrderUseCase { Order find(OrderId id) throws JsonProcessingException; }

// Good: only application and JDK types
interface FindOrderUseCase { OrderDto find(OrderIdDto id) throws OrderApplicationException; }
```

**APP-7**

```java
// Bad: the DTO holds a domain type and controls its own JSON
record OrderDto(OrderId id, @JsonProperty("sum") BigDecimal total) {}

// Good: plain values
record OrderDto(String id, BigDecimal total) {}
```

**APP-8**

```java
// Bad: anyone can change it after it was returned
class OrderDto {
    private String id;
    void setId(String id) {
        this.id = id;
    }
}

// Good
record OrderDto(String id) {}
```

**ADP-1**

```java
// Bad: the job reads and changes data itself
class ReminderJob {
    void run() {
        orderRepository.findUnpaid().forEach(Order::remind);
    }
}

// Good: the job only starts the use case
class ReminderJob {
    void run() {
        remindCustomers.remindNext();
    }
}
```

**ADP-2**

```java
// Bad: the name repeats the interface
class PaymentClientImpl implements PaymentClient {}

// Good: the name says what it talks to
class StripePaymentClient implements PaymentClient {}
```

**CNV-2**

```java
// Bad: the converter runs a query
class OrderConverter {
    OrderDto convert(Order o) {
        return new OrderDto(o.id(), customerRepository.find(o.customerId()).name());
    }
}

// Good: the caller hands in everything
class OrderConverter {
    static OrderDto convert(Order o, Customer c) {
        return new OrderDto(o.id(), c.name());
    }
}
```

### Pack `errors`

A failure leaves the application layer in one of two forms. What decides is whether the caller can do something
different because of it:

1. **The caller can act on it.** It gets its own application exception, with the plain data needed to decide.
2. **The caller can only report it.** It gets the feature's general application exception, with a message that is safe
   to show or store.

In both cases the application layer logs the details first, and they stay there: no inner exception as cause, no inner
message, no domain type.

```java
public void cancel(final OrderIdDto id) throws OrderAlreadyShippedException, OrderApplicationException {
    try {
        orders.get(OrderIdConverter.convert(id)).cancel();
    } catch (final OrderAlreadyShipped e) { // 1. the caller can offer a return instead
        LOGGER.info("Order {} not cancelled, it has already been shipped", id.value(), e);
        throw new OrderAlreadyShippedException(id);
    } catch (final OrderStoreUnavailable e) { // 2. the caller can only tell the user
        LOGGER.error("Order {} not cancelled, the store is unavailable", id.value(), e);
        throw new OrderApplicationException("The order could not be cancelled.");
    }
}
```

`OrderAlreadyShippedException` extends `OrderApplicationException`, so a caller that does not care about the difference
catches only the general one.

| ID | Rule | Prevents | Check |
|---|---|---|---|
| APP-5 | Application exceptions are all checked, or all unchecked | Failures that some callers handle and others miss | ArchUnit, `application.exception.kind` |
| EXC-1 | Outside the application layer, a rethrown exception keeps its cause | A log that hides what really failed | PMD `PreserveStackTrace` |
| EXC-2 | An application exception holds no cause and no domain or library type | Callers that dig out inner details | ArchUnit |
| EXC-3 | The application layer does not rethrow a caught exception unchanged | Inner exceptions that reach the caller | PMD |
| EXC-4 | A new application exception takes nothing from the caught one: not the cause, not its message | Inner details in a response or on a screen | PMD |
| EXC-5 | The application layer logs every exception it catches | Details that are lost once EXC-4 has kept them from the caller | PMD |
| EXC-6 | Domain exceptions are checked, so the compiler makes the use case handle them | A domain exception nobody thought of | ArchUnit, `domain.exception.kind` |
| EXC-7 | A caller of a use case catches only application exceptions, or everything | Callers that know the inside | ArchUnit |
| EXC-8 | A use case creates only application exceptions | A surprise such as `IllegalStateException` | ArchUnit |

APP-4 in `hexagonal` completes the set: a use case interface may not declare a domain or library exception. JDG-13 and
JDG-14 judge what these rules cannot see: whether the split into types is useful, and whether a message says too much.

**What a `catch` cannot reach.** With Spring's `@Transactional`, the commit happens after the method has returned. A
failure at commit, such as an optimistic lock conflict, therefore passes every `catch` inside the use case. Only a
wrapper outside the transaction can translate it: see SW-9. With that wrapper, a use case catches only the failures it
knows, and the wrapper translates the rest.

A project with unchecked domain exceptions sets `domain.exception.kind=unchecked`. The compiler then no longer helps,
and SW-9 is what guarantees the translation.

#### Examples

**APP-5**

```java
// Bad: one is checked and the other is not
class OrderApplicationException extends Exception {}
class InvoiceApplicationException extends RuntimeException {}

// Good: the same kind everywhere; this example assumes checked
class OrderApplicationException extends Exception {}
class InvoiceApplicationException extends Exception {}
```

**EXC-1**

```java
// Bad: the original stack trace is lost, and nothing was logged
class HttpCarrier {
    void book() throws CarrierUnavailable {
        try {
            call();
        } catch (final IOException e) {
            throw new CarrierUnavailable("Booking failed");
        }
    }
}

// Good: the cause travels up to the application layer, which logs it
class HttpCarrier {
    void book() throws CarrierUnavailable {
        try {
            call();
        } catch (final IOException e) {
            throw new CarrierUnavailable("Booking failed", e);
        }
    }
}
```

**EXC-2**

```java
// Bad: the caller can reach the inner exception and a domain object
class OrderApplicationException extends Exception {
    Order order;
    OrderApplicationException(String message, Throwable cause) {
        super(message, cause);
    }
}

// Good: a message for the caller, and plain data it can act on
class OrderAlreadyShippedException extends OrderApplicationException {
    final OrderIdDto orderId;
    OrderAlreadyShippedException(OrderIdDto id) {
        super("The order has already been shipped.");
        orderId = id;
    }
}
```

**EXC-3**

```java
// Bad: logged, but the caller still receives the inner exception
try {
    carrier.book(order);
} catch (final RuntimeException e) {
    LOGGER.error("Booking failed for {}", id, e);
    throw e;
}

// Good: logged, then translated
try {
    carrier.book(order);
} catch (final RuntimeException e) {
    LOGGER.error("Booking failed for {}", id, e);
    throw new OrderApplicationException("The order could not be placed.");
}
```

**EXC-4**

```java
// Bad: the inner message reaches the caller, and perhaps the user
try {
    carrier.book(order);
} catch (final CarrierUnavailable e) {
    LOGGER.error("Booking failed for {}", id, e);
    throw new OrderApplicationException("Failed: " + e.getMessage(), e);
}

// Good: the message is written for the caller
try {
    carrier.book(order);
} catch (final CarrierUnavailable e) {
    LOGGER.error("Booking failed for {}", id, e);
    throw new OrderApplicationException("The order could not be placed.");
}
```

**EXC-5**

```java
// Bad: the caller gets no details, and neither does the log
try {
    carrier.book(order);
} catch (final CarrierUnavailable e) {
    throw new OrderApplicationException("The order could not be placed.");
}

// Good: the log has the identifier and the stack trace
try {
    carrier.book(order);
} catch (final CarrierUnavailable e) {
    LOGGER.error("Booking failed for {}", id, e);
    throw new OrderApplicationException("The order could not be placed.");
}
```

**EXC-6**

```java
// Bad: a use case can forget this one, and the compiler says nothing
class OrderAlreadyShipped extends RuntimeException {}

// Good: the use case must catch it, because APP-4 forbids declaring it
class OrderAlreadyShipped extends Exception {}
```

**EXC-7**

```java
// Bad: the controller knows a domain exception
try {
    cancelOrder.cancel(id);
} catch (final shop.domain.order.OrderAlreadyShipped e) {
    return conflict();
}

// Good: it knows only what the use case promises
try {
    cancelOrder.cancel(id);
} catch (final OrderAlreadyShippedException e) {
    return conflict();
} catch (final OrderApplicationException e) {
    return serverError(e.getMessage());
}
```

**EXC-8**

```java
// Bad: the caller cannot know that this may happen
if (order.isEmpty()) { throw new IllegalStateException("No row in table orders for " + id); }

// Good
if (order.isEmpty()) {
    LOGGER.warn("Order {} not found", id);
    throw new OrderNotFoundException(id);
}
```

### Pack `aggregates` (ArchUnit)

An aggregate is a root entity and the parts that are loaded, checked and saved with it.

| ID | Rule | Prevents | Settings |
|---|---|---|---|
| AGG-1 | Every entity is marked as an aggregate root or as part of one | Entities that escape every other rule here | `root.annotation`, `part.annotation` |
| AGG-2 | An aggregate refers to another by identifier, also within a package; a part may point to its own root | Loading or saving more than one aggregate by accident | `root.annotation` |
| AGG-3 | A repository exists only for an aggregate root | Parts that change without the root's rules | `repository.name` |
| AGG-4 | A repository writes only its own root, in update and delete queries too | Changes the other aggregate never sees | `write.methods`, `modifying.annotation` |
| AGG-5 | A repository returns no other aggregate than its own | Two ways to load the same thing | `repository.name` |
| AGG-6 | A collection in an aggregate declares its maximum size | Aggregates that get slower for as long as they live | `collection.annotations`, `limit.annotation` |
| AGG-7 | Items that have their own repository are not also held in a collection | The cost of both designs and the benefit of neither | `repository.name` |
| AGG-8 | One use case method writes one kind of aggregate, or a family the profile names | Large transactions, lock conflicts and hidden coupling | `aggregate.families` |
| AGG-9 | A part is created only next to its root | Parts that the root has not checked | `part.annotation` |
| AGG-10 | A read-only repository offers no writes | A write path that nobody looks for | `readonly.repository.name` |
| AGG-11 | Nobody loads a whole table to filter it in memory | Queries that get slower with every row | `repository.name` |
| AGG-12 | A part belongs to one kind of root | Two roots that both think they own the data | `part.annotation` |

#### Lists that grow

A list inside an aggregate is loaded with it, and cannot be filtered or paged without going around the root. So:

- **Few items, with a known maximum:** keep them inside. The root guards rules across the whole list. AGG-6 makes the
  maximum visible; the root's own `add` method must enforce it.
- **No known maximum, or the items are searched:** make the item its own aggregate root. It holds the parent's
  identifier and has its own repository, which filters and pages in the database.

By the book, pulling items out only for performance is an anti-pattern, because the parent can no longer guard a rule
that spans them. That is the price, and it has to be paid somewhere: pass the needed items to the parent
(`order.completeIfDelivered(shipments)`), add a database constraint, or lock the parent. JDG-15 asks which of the two
designs fits, and JDG-16 asks whether the price was paid. AGG-7 stops the half-way design.

#### Examples

**AGG-1**

```java
// Bad: nothing says whether this is a root, so no aggregate rule applies
@Table(name = "shipment")
class Shipment { }

// Good
@AggregateRoot
@Table(name = "shipment")
class Shipment { }
```

**AGG-2**

```java
// Bad: loading an order can load the customer, and saving one can save both
@AggregateRoot
class Order { @ManyToOne Customer customer; }

// Good: another root by identifier, and a part that points to its own root
@AggregateRoot
class Order { @Embedded CustomerId customerId; @OneToMany List<OrderLine> lines; }

@Entity
class OrderLine { @ManyToOne Order order; }
```

**AGG-3**

```java
// Bad: a line can be changed without the order knowing
interface OrderLineRepository extends JpaRepository<OrderLine, Long> { }

// Good: lines are reached through their order
interface OrderRepository extends JpaRepository<Order, Long> { }
```

**AGG-4**

```java
// Bad: the invoice repository changes orders
interface InvoiceRepository extends JpaRepository<Invoice, Long> {
    @Modifying
    @Query("update Order o set o.status = 'INVOICED' where o.id = :id")
    void markInvoiced(Long id);
}

// Good: it writes invoices, and the order changes itself
interface InvoiceRepository extends JpaRepository<Invoice, Long> {
    @Modifying
    @Query("delete from Invoice i where i.deletedAt < :limit")
    void purgeDeletedBefore(Instant limit);
}
```

**AGG-5**

```java
// Bad
interface InvoiceRepository { Optional<Order> findOrderByInvoiceNumber(InvoiceNumber number); }

// Good: the invoice gives the order's identifier, and the order repository finds it
interface InvoiceRepository { Optional<Invoice> findByNumber(InvoiceNumber number); }
```

**AGG-6**

```java
// Bad: nothing says how many there can be
class Order { @OneToMany List<OrderLine> lines; }

// Good: declared, and enforced where lines are added
class Order {
    @OneToMany @Size(max = 100) List<OrderLine> lines;

    void add(OrderLine line) {
        Validate.isTrue(lines.size() < 100, "An order has at most 100 lines");
        lines.add(line);
    }
}
```

**AGG-7**

```java
// Bad: price changes have their own repository, and the product still loads them all
class Product { @OneToMany List<PriceChange> priceChanges; }
interface PriceChangeRepository { List<PriceChange> findByProductAndDateBetween(Product p, LocalDate from, LocalDate to); }

// Good: the price change is a root of its own, and the product has no list
@AggregateRoot
class PriceChange { @Embedded ProductId productId; LocalDate date; }
interface PriceChangeRepository {
    Page<PriceChange> findByProductIdAndDateBetween(ProductId id, LocalDate from, LocalDate to, Pageable page);
}
```

**AGG-8**

```java
// Bad: two aggregates in one transaction
void pay(OrderIdDto id) {
    order.markPaid();
    orders.save(order);
    account.addPoints(10);
    accounts.save(account);
}

// Good: the order publishes an event, and a handler updates the account in its own transaction
void pay(OrderIdDto id) {
    order.markPaid();
    orders.save(order);
}
```

A parent and its pulled-out items are often created together. List such a pair in the profile:
`aggregate.families=Order+Shipment`. JDG-17 judges whether an entry belongs there. The rule sees calls to a
repository's write methods. It does not see a loaded entity that is changed and saved by JPA on its own.

**AGG-9**

```java
// Bad: a converter in the application layer creates the part
OrderLine line = new OrderLine(productId, quantity);
order.add(line);

// Good: the root creates it
order.addLine(productId, quantity);
```

**AGG-10**

```java
// Bad: inherits save and delete
interface OrderReadOnlyRepository extends JpaRepository<Order, Long> { }

// Good: only what is declared
interface OrderReadOnlyRepository extends Repository<Order, Long> { List<Order> findByStatus(Status status); }
```

**AGG-11**

```java
// Bad
List<Order> open = orders.findAll().stream().filter(Order::isOpen).toList();

// Good: the database filters
List<Order> open = orders.findByStatus(Status.OPEN);
```

The rule reports every `findAll()` without arguments. A small table that cannot grow is a fair exception to record.

**AGG-12**

```java
// Bad: who deletes the address?
@AggregateRoot
class Customer { @OneToMany List<Address> addresses; }
@AggregateRoot
class Supplier { @OneToMany List<Address> addresses; }

// Good: each has its own copy, as a value
@AggregateRoot
class Customer { @ElementCollection Set<PostalAddress> addresses; }
@AggregateRoot
class Supplier { @ElementCollection Set<PostalAddress> addresses; }
```

### Pack `domain` (ArchUnit)

| ID | Rule | Prevents | Settings |
|---|---|---|---|
| DOM-4 | An identifier is built through a factory method, never a public constructor | Unvalidated identifiers | `identifier.base` |
| DOM-5 | An entity has no public setter | State changes that skip the entity's own rules | `entity.annotation` |
| DOM-6 | An entity has no public constructor | Entities created in an invalid state | `entity.annotation` |
| DOM-7 | An entity uses no repository | Entities that load data and need a database to test | `repository.name` |
| DOM-8 | An entity does not hand out its own collection | Callers that change its contents from outside | `entity.annotation` |
| DOM-9 | The domain does not log | Log lines standing in for returned results | `logger.types` |
| DOM-10 | A versioned entity is append-only: a change creates a new version | Lost history | `versioned.fields` |
| DOM-11 | State is written only from the entity's own package | Code that skips the state machine | `state.setter` |
| DOM-12 | The domain does not use telemetry | Tracing mixed into business rules | `telemetry.types` |
| DOM-13 | A value object does not change and is compared by value | Shared values that change behind someone's back | `value.annotations` |
| DOM-14 | A value object holds no entity | A value that drags a database row along | `value.annotations` |
| DOM-15 | An identifier in an entity has its own type, not `String` or `long` | Mixing up two identifiers | `entity.annotation` |
| DOM-16 | The database id stays inside persistence; other code uses the symbolic identifier | Code and data that break when rows move | `database.id.method` |
| DOM-18 | The domain is told the time, it does not read the clock | Rules that cannot be tested for a given day | `domain` |
| DOM-19 | A factory creates, it does not save | Saving that the use case does not control | `factory.name` |
| DOM-20 | One domain name means one thing | Two `Order` classes, and the wrong import | `domain` |
| DOM-21 | A repository returns `Optional` for a single result | A `null` that nobody expects | `repository.name` |
| DOM-22 | An entity states what identifies it | Confusing the database key with the identity | `identity.annotation` |

#### Examples

**DOM-4**

```java
// Bad: anyone can create an invalid identifier
class OrderId {
    public OrderId(String value) {
        this.value = value;
    }
}

// Good: there is one way in, and it checks
class OrderId {
    private OrderId(String value) {
        this.value = value;
    }
    static OrderId of(String value) {
        return new OrderId(requireUuid(value));
    }
}
```

**DOM-5**

```java
// Bad: any caller can set any status
class Order {
    public void setStatus(Status status) {
        this.status = status;
    }
}

// Good: the entity decides whether the change is allowed
class Order {
    public void cancel() throws OrderAlreadyShipped {
        if (shipped()) {
            throw new OrderAlreadyShipped(id);
        }
        status = Status.CANCELLED;
    }
}
```

**DOM-6**

```java
// Bad: an order without lines can exist
class Order { public Order() {} }

// Good: the only way to create one checks it
class Order {
    protected Order() {}
    static Order create(List<Line> lines) {
        return new Order(requireNotEmpty(lines));
    }
}
```

**DOM-7**

```java
// Bad: the entity runs a query
class Order {
    boolean isFirst(OrderRepository orders) {
        return orders.countByCustomer(customerId) == 0;
    }
}

// Good: the caller fetches, the entity decides
class Order {
    boolean qualifiesForWelcomeDiscount(long earlierOrders) {
        return earlierOrders == 0;
    }
}
```

**DOM-8**

```java
// Bad: order.getLines().clear() empties the order
class Order {
    public List<Line> getLines() {
        return lines;
    }
}

// Good: changes go through the entity
class Order {
    public List<Line> getLines() {
        return List.copyOf(lines);
    }
    public void add(Line line) {
        lines.add(line);
    }
}
```

**DOM-9**

```java
// Bad: the result exists only in the log
class PriceCalculator { void apply(Order o) { LOGGER.info("Applied {} discounts", count); } }

// Good: the result is returned, and the use case logs it
class PriceCalculator {
    DiscountResult apply(Order o) {
        return new DiscountResult(count);
    }
}
```

**DOM-10**

```java
// Bad: yesterday's prices are gone
class PriceList {
    int version;
    void setPrices(List<Price> prices) {
        this.prices = prices;
    }
}

// Good: a change adds a new version
class PriceListFactory {
    PriceList createNext(PriceList current, List<Price> prices) {
        return new PriceList(current.version() + 1, prices);
    }
}
```

**DOM-11**

```java
// Bad: code in another package skips the state machine
package shop.application.order;
class CancelOrderService {
    void cancel(Order order) {
        order.setStatus(Status.CANCELLED);
    }
}

// Good: it asks for the change by name
package shop.application.order;
class CancelOrderService {
    void cancel(Order order) throws OrderAlreadyShipped {
        order.cancel();
    }
}
```

**DOM-12**

```java
// Bad
class Order {
    void cancel() {
        Span.current().addEvent("cancelled");
    }
}

// Good: the use case traces the call
class CancelOrderService { @WithSpan public void cancel(OrderIdDto id) {} }
```

**DOM-13**

```java
// Bad: whoever shares this period can change it, and two equal periods are not equal
@Embeddable
class Period { LocalDate from; void setFrom(LocalDate from) { this.from = from; } }

// Good
@Embeddable
record Period(LocalDate from, LocalDate to) { }
```

**DOM-14**

```java
// Bad
record Discount(Customer customer, int percent) { }

// Good
record Discount(CustomerId customerId, int percent) { }
```

**DOM-15**

```java
// Bad: any string fits
class Order { String customerId; }

// Good
class Order { @Embedded CustomerId customerId; }
```

**DOM-16**

```java
// Bad: a service passes the row number around
report.include(order.getId());

// Good
report.include(order.getOrderId());
```

**DOM-18**

```java
// Bad: the test has to wait until the due date
boolean isOverdue() { return dueDate.isBefore(LocalDate.now()); }

// Good
boolean isOverdue(LocalDate today) { return dueDate.isBefore(today); }
```

**DOM-19**

```java
// Bad
Order create(CustomerId id) { return orders.save(new Order(id)); }

// Good: the use case saves
Order create(CustomerId id) { return new Order(id); }
```

**DOM-20**

```java
// Bad: domain.ordering.Order is the entity, domain.shared.Order is the incoming message
class OrderUpdater { void update(domain.ordering.Order order, domain.shared.Order incoming) { } }

// Good
class OrderUpdater { void update(Order order, ReceivedOrder incoming) { } }
```

**DOM-21**

```java
// Bad: null when there is none
interface OrderRepository { Order findByOrderId(OrderId id); }

// Good
interface OrderRepository { Optional<Order> findByOrderId(OrderId id); }
```

**DOM-22**

```java
// Bad: only the database key, which says nothing about the order
class Order { @Id Long id; OrderId orderId; }

// Good
class Order { @Id Long id; @Identity OrderId orderId; }
```

### Pack `events` (ArchUnit)

| ID | Rule | Prevents | Settings |
|---|---|---|---|
| EVT-1 | An event has the agreed name and package, a no-arg constructor, and carries only JDK types and enums | Stored events that can no longer be read after a model change | `event.base`, `event.name`, `event.package` |
| EVT-2 | Only the domain publishes domain events | Events that announce something the domain did not decide | `event.publisher` |
| EVT-3 | A handler has the agreed name and lives in infrastructure | Handlers nobody can find | `event.handler.base`, `event.handler.name` |
| EVT-4 | Every handler is registered | A handler that compiles, starts and never runs | `event.registrar` |
| EVT-5 | Every state transition publishes an event | Listeners that miss a change | `transition.method`, `publish.method` |

#### Examples

**EVT-1**

```java
// Bad: the stored event breaks when Order changes
class OrderPaid { Order order; }

// Good
package shop.domain.order.event;
class OrderPaidDomainEvent extends DomainEvent {
    String orderId;
    Instant paidAt;
    OrderPaidDomainEvent() {}
}
```

**EVT-2**

```java
// Bad: the controller announces something the domain has not decided
class OrderController {
    void pay(String id) {
        publisher.publish(new OrderPaidDomainEvent(id));
    }
}

// Good: the entity publishes when it really happened
class Order {
    void pay() {
        status = Status.PAID;
        publish(new OrderPaidDomainEvent(id));
    }
}
```

**EVT-3**

```java
// Bad: says neither what it does nor when
class OrderListener extends EventHandler {}

// Good: <effect>On<event>EventHandler, in infrastructure
class SendReceiptOnOrderPaidEventHandler extends EventHandler {}
```

**EVT-4**

```java
// Bad: SendReceipt… exists, but nobody registered it
class RegisterEventHandlers {
    void run() {
        register(new UpdateStockOnOrderPaidEventHandler());
    }
}

// Good
class RegisterEventHandlers {
    void run() {
        register(new UpdateStockOnOrderPaidEventHandler());
        register(new SendReceiptOnOrderPaidEventHandler());
    }
}
```

**EVT-5**

```java
// Bad: listeners never hear about it
class Order {
    void transitionToPaid() {
        status = Status.PAID;
    }
}

// Good
class Order {
    void transitionToPaid() {
        status = Status.PAID;
        publish(new OrderPaidDomainEvent(id));
    }
}
```

### Pack `spring-jpa` (ArchUnit)

| ID | Rule | Prevents | Settings |
|---|---|---|---|
| APP-2 | A use case is transactional and rolls back on every exception | Half-finished work committed after a checked exception | `transactional.annotation` |
| APP-6 | Transactions start only in the application layer | Unclear transaction boundaries | `transaction.annotations` |
| DOM-1 | An entity has the agreed base class and schema, and a no-arg constructor that is not public | Tables in the wrong schema; empty entities | `entity.base`, `entity.schema` |
| DOM-2 | An enum column is stored by name | Data that changes meaning when the enum is reordered | `enumerated.annotation` |
| DOM-17 | `hashCode` of an entity does not use the generated id | Entities that get lost in a set when they are saved | `id.annotation` |
| DOM-23 | Associations are loaded lazily | Queries nobody asked for | `association.annotations` |
| ADP-3 | Scheduled methods live in the scheduling packages | Background work nobody knows about | `scheduling` |
| ADP-4 | A scheduled method contains a catch-all | A failure without context in the logs | `scheduled.annotation` |
| ADP-5 | A blocking wait is given a timeout | A thread that hangs for ever | `blocking.methods` |
| ADP-6 | The serializer is configured in one place | The same object serialized in two ways | `serializer.types`, `serializer.factory` |
| ADP-7 | A bean has exactly one constructor | Unclear or partial injection | `bean.annotations` |

#### Examples

**APP-2**

```java
// Bad: Spring commits when a checked exception is thrown
@Transactional class PlaceOrderService {}

// Good
@Transactional(rollbackFor = Exception.class) class PlaceOrderService {}
```

**APP-6**

```java
// Bad: a domain service starts its own transaction
package shop.domain.order;
@Transactional class PriceCalculator {}

// Good: only the use case does
package shop.application.order;
@Transactional(rollbackFor = Exception.class) class PlaceOrderService {}
```

**DOM-1**

```java
// Bad: no schema, and a public empty constructor
@Entity @Table(name = "orders") class Order { public Order() {} }

// Good
@Entity @Table(name = "orders", schema = "shop") class Order extends BaseEntity {
    protected Order() {}
}
```

**DOM-2**

```java
// Bad: stored as 0, 1, 2; a new value in the middle changes old rows
class Order { @Enumerated Status status; }

// Good
class Order { @Enumerated(EnumType.STRING) Status status; }
```

**ADP-3**

```java
// Bad: background work hidden in a storage class
package shop.infrastructure.storage;
class S3OrderStore { @Scheduled(fixedDelay = 60_000) void cleanUp() {} }

// Good
package shop.infrastructure.scheduling;
class CleanUpJob {
    @Scheduled(fixedDelay = 60_000) void run() {
        cleanUpOrders.cleanUp();
    }
}
```

**ADP-4**

```java
// Bad: a failure is logged without saying which job it was
@Scheduled(fixedDelay = 60_000) void run() { remindCustomers.remindNext(); }

// Good
@Scheduled(fixedDelay = 60_000) void run() {
    try {
        remindCustomers.remindNext();
    } catch (final Exception e) {
        LOGGER.error("Reminder job failed", e);
    }
}
```

**ADP-5**

```java
// Bad: waits for ever if the server never answers
Payment pay() { return webClient.get().retrieve().bodyToMono(Payment.class).block(); }

// Good
Payment pay() {
    return webClient.get().retrieve().bodyToMono(Payment.class).block(Duration.ofSeconds(10));
}
```

**ADP-6**

```java
// Bad: this one writes dates in another format than the rest
class QueueOrderPublisher { private final ObjectMapper json = new ObjectMapper(); }

// Good
class QueueOrderPublisher { private final ObjectMapper json = ObjectMapperFactory.create(); }
```

**ADP-7**

```java
// Bad: which one does the framework use?
@Service class PriceService {
    PriceService() {}
    PriceService(PriceRepository prices) {
        this.prices = prices;
    }
}

// Good
@Service class PriceService {
    PriceService(PriceRepository prices) {
        this.prices = prices;
    }
}
```

**DOM-17**

```java
// Bad: the id is null until the entity is saved, so the hash changes while it is in a set
public int hashCode() { return Objects.hash(id); }

// Good: the symbolic identifier exists from the start
public int hashCode() { return orderId.hashCode(); }
```

**DOM-23**

```java
// Bad: to-one associations are eager by default
class OrderLine { @ManyToOne Order order; }

// Good
class OrderLine { @ManyToOne(fetch = FetchType.LAZY) Order order; }
```

### Pack `api` (ArchUnit)

| ID | Rule | Prevents | Settings |
|---|---|---|---|
| API-1 | A REST controller implements a generated interface | Endpoints that drift from the contract | `rest.annotation`, `generated` |
| API-2 | Every endpoint is traced | Requests missing from the traces | `endpoint.annotations`, `tracing.annotation` |

#### Examples

**API-1**

```java
// Bad: the path and types can drift from the contract
@RestController class OrderController {
    @GetMapping("/order/{id}") OrderResponse get(String id) {
        return find(id);
    }
}

// Good: the contract generates OrdersApi
@RestController class OrderController implements OrdersApi {
    @Override public OrderResponse getOrder(String id) {
        return find(id);
    }
}
```

**API-2**

```java
// Bad
class OrderController implements OrdersApi {
    public OrderResponse getOrder(String id) {
        return find(id);
    }
}

// Good
class OrderController implements OrdersApi {
    @WithSpan public OrderResponse getOrder(String id) {
        return find(id);
    }
}
```

### Pack `java`

| ID | Rule | Prevents | Check |
|---|---|---|---|
| OPT-1 | `Optional` is not a parameter type | Three states where two are meant | PMD |
| SWI-1 | A `default` arm throws | A new enum value or subtype that is silently ignored | PMD |
| CNV-1 | A converter is stateless: static methods and a private constructor | Mapping code that grows dependencies | ArchUnit, `converter.name` |

#### Examples

**OPT-1**

```java
// Bad: null, empty or a value?
Money price(Order order, Optional<Discount> discount) { return null; }

// Good: two methods, or a value that means "none"
Money price(Order order) { return price(order, Discount.NONE); }
Money price(Order order, Discount discount) { return discount.applyTo(order.total()); }
```

**SWI-1**

```java
// Bad: a new status is treated as open, and nobody notices
boolean isOpen(Status s) {
    return switch (s) {
        case CANCELLED -> false;
        default -> true;
    };
}

// Good: list every value, so the compiler reports a new one
boolean isOpen(Status s) {
    return switch (s) {
        case CANCELLED, SHIPPED -> false;
        case NEW, PAID -> true;
    };
}
```

**CNV-1**

```java
// Bad: can be created, and can grow fields
class OrderConverter {
    OrderDto convert(Order order) {
        return new OrderDto(order.id());
    }
}

// Good
final class OrderConverter {
    private OrderConverter() {}
    static OrderDto convert(Order order) {
        return new OrderDto(order.id());
    }
}
```

### Pack `tests-db`

| ID | Rule | Prevents | Check |
|---|---|---|---|
| TST-1 | Tests mock only the types listed as external boundaries | Tests that pass while the real parts do not fit together | ArchUnit on test classes |
| TST-2 | Test names follow the project's pattern | Test reports that do not say what broke | ArchUnit on test classes |
| MIG-1 | Migration files follow the project's name pattern | Migrations that run in the wrong order, or not at all | Script |
| MIG-2 | A released migration is never edited | Databases that differ between environments | Diff against the last release |

House style that prevents no defect, such as prefixes for local variables or comments that mark test sections, is left
out. A project can add it to its own rules.

#### Examples

**TST-1**

```java
// Bad: the test replaces the project's own code
class PlaceOrderTest {
    @MockitoBean OrderRepository orders;
    @MockitoBean PriceCalculator prices;
}

// Good: only the outside world is replaced
class PlaceOrderTest {
    @MockitoBean PaymentClient payments;
    @Autowired OrderRepository orders;
}
```

**TST-2**

```java
// Bad, for the pattern when…_should…
@Test void testCancel2() {}

// Good
@Test void whenOrderIsShipped_shouldRefuseToCancel() {}
```

**MIG-1**

```text
Bad:  V7__fix.sql
Good: V2026.03.14.1__add_paid_at_to_orders.sql
```

**MIG-2**

```text
Bad:  edit V2026.03.14.1__add_paid_at_to_orders.sql after it was released
Good: add  V2026.04.02.1__make_paid_at_nullable.sql
```

## LLM guardrails (pack `judgement`)

Each is one question about one change. **Ask when** is a deterministic filter that decides whether the model is called
at all. The last two columns are the seed for the eval pair: a change that breaks the rule, and a similar one that
keeps it.

| ID     | Question                                                                                                                 | Ask when                                                                | Breaks it                                                                            | Keeps it                                                             |
|--------|--------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------|--------------------------------------------------------------------------------------|----------------------------------------------------------------------|
| JDG-1  | Does the use case decide something the domain should decide?                                                             | A use case gets an `if` or `switch` that is more than an empty check    | `if (order.getStatus() == PAID && order.getAge() > 30) order.setStatus(ARCHIVED)`    | `if (order.canBeArchived()) order.archive()`                         |
| JDG-2  | Does a service compute something from data that one entity owns?                                                         | A domain service calls two or more getters on the same entity           | `invoice.getDueDate().isBefore(today) && !invoice.isPaid()` in a service             | `invoice.isOverdue(today)`                                           |
| JDG-3  | When a step fails, is the choice between recording the failure and rolling back for a retry deliberate?                  | A `catch` in a use case is added or changed                             | An exception marks the order FAILED and is then rethrown, so the mark is rolled back | The failure mode is named, and the code commits or rethrows to match |
| JDG-4  | Is everything read before the first external write, and does state change only after the external call succeeds?         | A service calls an external port                                        | The order becomes SENT, then the carrier is called                                   | The carrier is called, then the order becomes SENT                   |
| JDG-5  | Can a handler run twice for the same event without harm?                                                                 | An event handler is added or changed                                    | The handler adds 10 points to a balance                                              | The handler records points for this event ID, once                   |
| JDG-6  | Is an expected outcome returned as a value and not thrown?                                                               | A new exception type or `throws` appears                                | `NoActiveDiscountException` when a customer has none                                 | An empty result                                                      |
| JDG-7  | Can a log line or exception message contain personal data?                                                               | A log call, `toString` or exception message changes                     | `"Invalid address: " + address`                                                      | `"Invalid address for customer {}", customerId`                      |
| JDG-8  | Is a port named for what the domain needs, and does it serve one kind of caller?                                         | A port is added or changed                                              | `RestQueueGateway` with methods for both ordering and reporting                      | `PaymentRequests` with `request`                                     |
| JDG-9  | Is a value stored that depends on parameters given when reading?                                                         | A field is added to an entity or stored type                            | Storing `isOverdue`                                                                  | Storing the due date and computing it when read                      |
| JDG-10 | Would the test fail if the behaviour were broken?                                                                        | A test is added or changed                                              | Asserts that an order is missing from a list that is always empty                    | First asserts that another order is in the list                      |
| JDG-11 | Do the name and documentation match what the method does, failures included?                                             | A use case interface or port changes                                    | `findOrder` creates the order if it is missing                                       | `findOrCreateOrder`                                                  |
| JDG-12 | Does the type itself enforce its invariant, and not only its factory?                                                    | A factory is added, or gets validation                                  | The factory checks that the amount is positive, the constructor accepts anything     | The constructor checks it                                            |
| JDG-13 | Does each application exception let the caller do something different, and does every other failure use the general one? | An application exception type, or a `throw` of one, is added or changed | Separate types for a database failure and a timeout, but none for "already shipped"  | Only "already shipped" has its own type                              |
| JDG-14 | Does the message or data of an application exception reveal how the system works inside?                                 | The text or fields of an application exception change                   | `"Timeout calling the carrier API"`                                                  | `"The order could not be cancelled."`                                |
| JDG-15 | Can this collection grow without limit, or will its items be searched?                                                   | A collection field or its declared maximum is added or changed          | `Product.priceChanges`, one more for every price change                              | `Order.lines`, at most 100, always shown together                    |
| JDG-16 | Now that the items are their own aggregate, is every rule that spans them still protected?                               | An aggregate root refers to a parent by identifier, or an item type becomes a root | "At most one active price" checked by a query, then saved                            | The same check, backed by a unique constraint                        |
| JDG-17 | Must these aggregates really change in the same transaction?                                                             | AGG-8 reports a method, or `aggregate.families` changes                 | Paying an order also updates loyalty points                                          | An order and its first shipment, useless without each other          |
| JDG-18 | Does the aggregate hold only what its own rules need together?                                                           | A field or association is added to an aggregate                         | The order gets the customer's newsletter settings                                    | The order gets a credit limit that its own total is checked against  |
| JDG-19 | Would separate types make the invalid combinations impossible?                                                           | An entity gets a nullable field next to a type or status enum           | `Payment` with a `type`, a nullable card and a nullable invoice address              | A sealed `Payment` with `CardPayment` and `InvoicePayment`           |

How to keep them measurable:

- **One rule per call.** The answer is a verdict with file, line and reason. A prompt that judges all rules at once
  cannot be measured per rule.
- **Pairs that differ only in what matters.** Otherwise the model can pass by recognising the surroundings.
- **Several pairs per rule, some held back** from whoever tunes the prompt.
- **Advisory until measured.** A rule may block a change once it reaches the pass rate set for it.
- **The examples above are seeds.** No LLM guardrail has been written or evaluated yet.

### Examples

**JDG-1**

```java
// Bad: the use case knows when an order may be archived
if (order.getStatus() == Status.PAID && order.getAgeInDays() > 30) { order.archive(); }

// Good: the order knows
if (order.canBeArchived(today)) { order.archive(); }
```

**JDG-2**

```java
// Bad: a service works out what the invoice knows
boolean overdue = invoice.getDueDate().isBefore(today) && !invoice.isPaid();

// Good
boolean overdue = invoice.isOverdue(today);
```

**JDG-3**

```java
// Bad: FAILED is saved, then the exception rolls it back
try {
    carrier.book(order);
} catch (final CarrierUnavailable e) {
    LOGGER.error("Booking failed for {}", id, e);
    order.markFailed();
    throw new OrderApplicationException("The order could not be booked.");
}

// Good: the choice has a name, and the code follows it
try {
    carrier.book(order);
} catch (final CarrierUnavailable e) {
    LOGGER.error("Booking failed for {}", id, e);
    if (onFailure == OnFailure.ROLL_BACK_AND_RETRY) {
        throw new OrderApplicationException("The order could not be booked.");
    }
    order.markFailed();
}
```

**JDG-4**

```java
// Bad: if the call fails, the order says SENT but nothing was sent
order.markSent();
carrier.book(order);

// Good: read first, call, then change state
Address address = addresses.find(order.addressId());
carrier.book(order, address);
order.markSent();
```

**JDG-5**

```java
// Bad: the same event delivered twice gives double points
void handle(OrderPaidDomainEvent event) { account.addPoints(10); }

// Good: the second delivery changes nothing
void handle(OrderPaidDomainEvent event) {
    if (!points.existsFor(event.id())) {
        points.save(Points.of(event.id(), 10));
    }
}
```

**JDG-6**

```java
// Bad: having no discount is normal, not a failure
Discount activeDiscount(CustomerId id) throws NoActiveDiscountException { return find(id); }

// Good
Optional<Discount> activeDiscount(CustomerId id) { return find(id); }
```

**JDG-7**

```java
// Bad
LOGGER.warn("Invalid address: {}", customer.address());

// Good
LOGGER.warn("Invalid address for customer {}", customer.id());
```

**JDG-8**

```java
// Bad: named for the technology, and serves two kinds of caller
interface RestQueueGateway {
    void postPayment(Payment payment);
    List<Sale> monthlySales();
}

// Good: one port for each need
interface PaymentRequests { void request(Payment payment); }
interface SalesFigures { List<Sale> monthlySales(); }
```

**JDG-9**

```java
// Bad: wrong from tomorrow
class Invoice {
    LocalDate dueDate;
    boolean overdue;
}

// Good: worked out when someone asks
class Invoice {
    LocalDate dueDate;
    boolean isOverdue(LocalDate today) {
        return dueDate.isBefore(today);
    }
}
```

**JDG-10**

```java
// Bad: also passes when the search returns nothing at all
assertThat(search.openOrders()).doesNotContain(cancelledOrder);

// Good: proves that the search works
assertThat(search.openOrders()).contains(openOrder).doesNotContain(cancelledOrder);
```

**JDG-11**

```java
// Bad: the name hides a write
Order findOrder(OrderId id) {
    return orders.find(id).orElseGet(() -> orders.save(Order.create(id)));
}

// Good
Order findOrCreateOrder(OrderId id) {
    return orders.find(id).orElseGet(() -> orders.save(Order.create(id)));
}
```

**JDG-12**

```java
// Bad: only the factory checks
class DiscountFactory {
    Discount create(int percent) {
        if (percent > 100) {
            throw new IllegalArgumentException("percent");
        }
        return new Discount(percent);
    }
}
class Discount {
    Discount(int percent) {
        this.percent = percent;
    }
}

// Good: no invalid discount can exist
class Discount {
    Discount(int percent) {
        if (percent > 100) {
            throw new IllegalArgumentException("percent");
        }
        this.percent = percent;
    }
}
```

**JDG-13**

```java
// Bad: two types for one reaction, and none for the case the caller could act on
class OrderDatabaseException extends OrderApplicationException {}
class OrderCarrierTimeoutException extends OrderApplicationException {}
void cancel(OrderIdDto id) throws OrderApplicationException {
    throw new OrderApplicationException("Cancelling failed: already shipped");
}

// Good: a type of its own only where the caller can do something different
class OrderAlreadyShippedException extends OrderApplicationException { final OrderIdDto orderId; }
void cancel(OrderIdDto id) throws OrderAlreadyShippedException, OrderApplicationException {}
```

**JDG-14**

```java
// Bad: nothing is copied from the inner exception, so EXC-4 passes, but the text still tells
throw new OrderApplicationException("Timeout calling the carrier API while updating table orders");

// Good
throw new OrderApplicationException("The order could not be cancelled. Try again later.");
```

**JDG-15**

```java
// Bad: ten years of price changes are loaded to show one product
class Product { @OneToMany @Size(max = 100_000) List<PriceChange> priceChanges; }

// Good: few, and the order's total needs all of them
class Order { @OneToMany @Size(max = 100) List<OrderLine> lines; }
```

**JDG-16**

```java
// Bad: two requests at once can both pass the check
if (!prices.existsActiveFor(productId)) { prices.save(Price.active(productId, amount)); }

// Good: the same check, and the table refuses a second active price
@Table(uniqueConstraints = @UniqueConstraint(columnNames = {"product_id", "active_marker"}))
class Price { }
```

**JDG-17**

```java
// Bad: points can be added a second later without harm
orders.save(order.paid());
accounts.save(account.withPoints(10));

// Good: an order that waits for shipments must have them
orders.save(order);
shipments.saveAll(Shipment.planFor(order));
```

**JDG-18**

```java
// Bad: no rule in the order looks at this
class Order { Money total; boolean customerWantsNewsletter; }

// Good: the order checks its total against the limit
class Order { Money total; Money creditLimit; }
```

**JDG-19**

```java
// Bad: a card payment with an invoice address compiles
class Payment { PaymentType type; Card card; Address invoiceAddress; }

// Good
sealed interface Payment permits CardPayment, InvoicePayment { }
record CardPayment(Card card) implements Payment { }
record InvoicePayment(Address invoiceAddress) implements Payment { }
```

## Move into the software

| ID   | The factory does                                                                                                                                   | Instead of a rule saying            | Replaces or supports       |
|------|----------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------|----------------------------|
| SW-1 | Holds a lock so only one build runs per checkout                                                                                                   | "Never run two builds at once"      |                            |
| SW-2 | Formats the code before each commit                                                                                                                | "Follow the code style"             |                            |
| SW-3 | Builds the commit subject from the ticket and checks its length                                                                                    | "Prefix the subject, keep it short" |                            |
| SW-4 | Generates the migration file name                                                                                                                  | "Name migrations like this"         | MIG-1                      |
| SW-5 | Generates an event with its handler, registration and test                                                                                         | "Remember to register the handler"  | EVT-1, EVT-3, EVT-4        |
| SW-6 | Generates an identifier with its converter                                                                                                         | "Copy an existing one"              | DOM-4, CNV-1               |
| SW-7 | Generates a use case with interface, implementation and exception                                                                                  | "Copy an existing one"              | APP-2, APP-3, APP-5, EXC-2 |
| SW-8 | Runs the checks and reads their exit codes                                                                                                         | "Check that the build passed"       |                            |
| SW-9 | Generates a wrapper around every use case, outside the transaction, that logs an unexpected exception and throws the general application exception | "Remember to catch everything"      | EXC-3, EXC-5               |
| SW-10 | Generates an aggregate: marked root, identifier, repository, factory and test                                                                      | "Copy an existing one"              | AGG-1, AGG-3, DOM-22       |

Keep the matching guardrail next to a generator. The generator makes the right thing easy; the guardrail catches later
edits.

## How far the rules are proven

- **The 73 ArchUnit rules** run from one source file, `assets/generic/GuardrailProbe.java`, that takes everything
  project-specific from the profile. `assets/generic/check-sample.sh` runs them on a small invented shop
  (`sample-project.txt`): every rule catches the bad code, and every rule except LAY-10 is also shown to pass good code.
- **They also run unchanged on a real service** of about 760 classes with a different profile. AGG-1, AGG-3 and DOM-22
  are skipped there, because its entities are not marked.
- **AGG-1 to AGG-5, AGG-7 and DOM-22** were also tried on a small example with the real jMolecules annotations. The
  sample shop uses stand-ins for them.
- **The 6 PMD rules** in `assets/generic/pmd-rules.xml` were tried on good and bad examples. PMD does not read the
  profile, so that file holds the package pattern of the application layer.
- **The code examples** in this document are checked for valid Java syntax only. They leave out imports, fields and
  other code that does not matter for the rule.
- **TST-1, TST-2, MIG-1 and MIG-2** are described but have no implementation yet.
- The probe measures. In a project the same conditions become ArchUnit tests, with `FreezingArchRule` for a ratchet.

Two lessons for writing more rules:

- **Select by annotation and package, not by class name.** A class that breaks the naming convention otherwise escapes
  every other rule too.
- **Report how many classes a rule selected.** A rule that selects nothing always passes.

## What the factory needs

1. **Packs and profiles.** The factory's `guardrails.json` holds a project's own checks. It has no notion of a shared
   pack or a profile.
2. **A place for LLM guardrails.** `checks` promise the same verdict for the same code, which a model cannot give.
   They need their own list: question, filter, model, eval cases and required pass rate.
3. **Protection.** Ratchet records fit `shrinkOnlyPaths`. The profile belongs under `protectedPaths`: whoever can edit
   the profile can switch a rule off.
4. **A step for marking the model.** The `aggregates` rules need to know which entities are roots. In a new project the
   generator marks them (SW-10). In an existing one, a model can propose the marks, but a person has to confirm them.
5. **Four results, not two.** A rule can pass, fail, be skipped because a setting is missing, or select nothing. The
   last two must be shown, or they look like a pass.
6. **Proof for each rule.** A rule enters a pack only with a bad example it catches and a good one it passes. For LLM
   guardrails the eval pairs do this.
