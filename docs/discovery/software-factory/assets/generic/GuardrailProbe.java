import com.tngtech.archunit.core.domain.*;
import com.tngtech.archunit.core.domain.properties.HasAnnotations;
import com.tngtech.archunit.core.importer.ClassFileImporter;
import com.tngtech.archunit.library.dependencies.SlicesRuleDefinition;
import java.io.Reader;
import java.nio.file.*;
import java.util.*;
import java.util.function.*;
import java.util.stream.*;

/**
 * Measures the ArchUnit rules of the guardrail catalogue against compiled classes.
 * Everything project-specific comes from a profile (.properties), so the rules hold no project names.
 * Prints per rule: classes selected, classes that break it, and which.
 * SKIPPED = the profile lacks a setting the rule needs. VACUOUS = it selected nothing, so its zero means nothing.
 *
 * Usage: java -cp archunit.jar:slf4j-api.jar GuardrailProbe.java profile.properties classes-dir
 */
public class GuardrailProbe {
    static final Properties P = new Properties();
    static JavaClasses all;

    static List<String> list(String key) {
        return Arrays.stream(P.getProperty(key, "").split(",")).map(String::trim).filter(s -> !s.isEmpty()).toList();
    }
    static String one(String key) { return P.getProperty(key, "").trim(); }
    /** Packages in the profile are relative to root. */
    static boolean in(JavaClass c, String... keys) {
        return Arrays.stream(keys).flatMap(k -> list(k).stream())
                .anyMatch(p -> (c.getPackageName() + ".").startsWith(one("root") + "." + p + "."));
    }
    static boolean named(JavaClass c, String key) { return !one(key).isEmpty() && c.getSimpleName().matches(one(key)); }
    static boolean ann(HasAnnotations<?> c, String key) {
        return c.getAnnotations().stream().anyMatch(a -> list(key).contains(a.getRawType().getName()));
    }
    static boolean sub(JavaClass c, String key) {
        return !one(key).isEmpty() && c.isAssignableTo(one(key)) && !c.getName().equals(one(key));
    }
    static boolean prefixed(JavaClass c, String key) { return list(key).stream().anyMatch(p -> c.getName().startsWith(p)); }
    static boolean is(JavaMember m, JavaModifier x) { return m.getModifiers().contains(x); }
    static boolean pub(JavaMember m) { return is(m, JavaModifier.PUBLIC); }
    static String join(Stream<String> s) {
        final String r = s.distinct().sorted().collect(Collectors.joining(","));
        return r.isEmpty() ? null : r;
    }
    static String deps(JavaClass c, Predicate<JavaClass> t) {
        return join(c.getDirectDependenciesFromSelf().stream().map(d -> d.getTargetClass()).filter(t).map(JavaClass::getSimpleName));
    }
    static boolean collection(JavaMethod m) {
        return pub(m) && !is(m, JavaModifier.STATIC) && m.getName().startsWith("get") && m.getRawParameterTypes().isEmpty()
                && m.getRawReturnType().getName().matches("java.util.(List|Set|Collection|Map)");
    }
    static Stream<TryCatchBlock> useCaseTries(JavaClass c) {
        return c.getCodeUnits().stream().flatMap(u -> u.getTryCatchBlocks().stream())
                .filter(b -> !b.getCaughtThrowables().isEmpty())
                .filter(b -> b.getAccessesContainedInTryBlock().stream().anyMatch(a -> in(a.getTargetOwner(), "application") && named(a.getTargetOwner(), "usecase.name")));
    }
    static boolean entity(JavaClass c) { return ann(c, "entity.annotation"); }
    static boolean repository(JavaClass c) { return c.isInterface() && named(c, "repository.name"); }
    /** The entity a repository is for: the entity among its type arguments, or that of the repository extending it. */
    static Optional<JavaClass> managed(JavaClass repo) {
        final Optional<JavaClass> own = repo.getInterfaces().stream().filter(i -> i instanceof JavaParameterizedType)
                .flatMap(i -> ((JavaParameterizedType) i).getActualTypeArguments().stream()).map(JavaType::toErasure).filter(GuardrailProbe::entity).findFirst();
        return own.isPresent() ? own : repo.getAllSubclasses().stream().filter(JavaClass::isInterface).map(GuardrailProbe::managed).flatMap(Optional::stream).findFirst();
    }
    static Set<JavaClass> stored;
    static boolean hasRepository(JavaClass c) {
        if (stored == null) stored = all.stream().filter(GuardrailProbe::repository).map(GuardrailProbe::managed).flatMap(Optional::stream).collect(Collectors.toSet());
        return stored.contains(c);
    }
    /** Without a marker annotation, an entity with its own repository counts as an aggregate root. */
    static boolean root(JavaClass c) { return entity(c) && (one("root.annotation").isEmpty() ? hasRepository(c) : ann(c, "root.annotation")); }
    static boolean part(JavaClass c) { return entity(c) && !root(c); }
    static Stream<JavaField> state(JavaClass c) { return c.getFields().stream().filter(f -> !is(f, JavaModifier.STATIC)); }
    static boolean many(JavaField f) { return f.getRawType().getName().matches("java.util.(List|Set|Collection|Map|SortedSet)"); }
    static boolean write(String name) { return name.matches(one("write.methods")); }
    static boolean value(JavaClass c) { return in(c, "domain") && !entity(c) && !c.isInterface() && (c.isRecord() || ann(c, "value.annotations")); }
    /** Roots saved or deleted by a method, following calls into the application and domain layers. */
    static void written(JavaCodeUnit m, Set<JavaCodeUnit> seen, Set<String> out) {
        if (!seen.add(m) || m.getOwner().getName().equals(one("event.publisher"))) return;
        Stream.concat(m.getMethodCallsFromSelf().stream(), m.getMethodReferencesFromSelf().stream()).forEach(k -> {
            final JavaClass o = k.getTargetOwner();
            if (repository(o)) {
                if (write(k.getName())) managed(o).ifPresent(r -> out.add(r.getSimpleName()));
            } else if (in(o, "application", "domain")) {
                Stream.concat(Stream.of(o), o.getAllSubclasses().stream()).flatMap(c -> c.getMethods().stream())
                        .filter(x -> x.getName().equals(k.getName()) && x.getRawParameterTypes().equals(k.getTarget().getRawParameterTypes()))
                        .forEach(x -> written(x, seen, out));
            }
        });
    }
    /** One root, or roots that the profile names as written together: a parent and its pulled-out items. */
    static boolean family(Set<String> roots) {
        return roots.size() < 2 || list("aggregate.families").stream().anyMatch(f -> List.of(f.split("\\+")).containsAll(roots));
    }
    static Set<String> written(JavaCodeUnit m) { final Set<String> out = new TreeSet<>(); written(m, new HashSet<>(), out); return out; }
    static boolean ready(String id, String needs) {
        final String missing = join(Arrays.stream(needs.split(" ")).filter(k -> !k.isEmpty() && one(k).isEmpty()));
        if (missing != null) System.out.printf("%-7s SKIPPED, profile lacks %s%n", id, missing);
        return missing == null;
    }
    static void rule(String id, String needs, String text, Predicate<JavaClass> subject, Function<JavaClass, String> breach) {
        if (!ready(id, needs)) return;
        int n = 0;
        final List<String> bad = new ArrayList<>();
        for (final JavaClass c : all) {
            if (!subject.test(c)) continue;
            n++;
            final String m = breach.apply(c);
            if (m != null) bad.add(c.getName().replace(one("root") + ".", "") + (m.isEmpty() ? "" : " [" + m + "]"));
        }
        Collections.sort(bad);
        System.out.printf("%-7s %4d selected %3d break  %s%s%n", id, n, bad.size(), n == 0 ? "VACUOUS " : "", text);
        bad.forEach(b -> System.out.println("            - " + b));
    }

    public static void main(String[] args) throws Exception {
        try (Reader r = Files.newBufferedReader(Path.of(args[0]))) { P.load(r); }
        all = new ClassFileImporter().importPath(Path.of(args[1]));
        final Predicate<JavaClass> entity = c -> ann(c, "entity.annotation");
        final Predicate<JavaClass> repo = c -> c.isInterface() && named(c, "repository.name");
        final Predicate<JavaClass> appBean = c -> in(c, "application") && ann(c, "bean.annotations");
        final Predicate<JavaClass> useCase = c -> in(c, "application") && c.isInterface() && named(c, "usecase.name");
        final Predicate<JavaClass> dto = c -> in(c, "application") && named(c, "dto.name") && !c.isInterface() && !c.isEnum();
        final Predicate<JavaClass> appException = c -> in(c, "application") && c.isAssignableTo(Throwable.class);
        final Predicate<JavaClass> event = c -> sub(c, "event.base");
        final Predicate<JavaClass> handler = c -> sub(c, "event.handler.base");
        final Predicate<JavaClass> converter = c -> named(c, "converter.name") && !in(c, "generated") && !c.isNestedClass();
        final Predicate<JavaClass> scheduled = c -> c.getMethods().stream().anyMatch(m -> ann(m, "scheduled.annotation"));
        final Predicate<JavaClass> endpoint = c -> ann(c, "endpoint.annotations");

        rule("LAY-1", "domain", "domain depends on no outer layer", c -> in(c, "domain"), c -> deps(c, t -> in(t, "application", "infrastructure", "controller", "generated")));
        rule("LAY-2", "application controller", "application does not depend on controller", c -> in(c, "application"), c -> deps(c, t -> in(t, "controller")));
        rule("LAY-3", "application infrastructure", "application uses no infrastructure", c -> in(c, "application"), c -> deps(c, t -> in(t, "infrastructure") && !in(t, "infrastructure.shared")));
        rule("LAY-4", "controller domain.internal", "controller uses no domain model or service", c -> in(c, "controller"), c -> deps(c, t -> in(t, "domain.internal")));
        rule("LAY-5", "infrastructure controller", "infrastructure does not depend on controller", c -> in(c, "infrastructure"), c -> deps(c, t -> in(t, "controller")));
        rule("LAY-6", "infrastructure infrastructure.driving", "only driving adapters call the application layer", c -> in(c, "infrastructure") && !in(c, "infrastructure.driving"), c -> deps(c, t -> in(t, "application")));
        rule("LAY-7", "generated controller", "generated API types stay in controller", c -> !in(c, "controller", "generated"), c -> deps(c, t -> in(t, "generated")));
        rule("LAY-8", "technology.types", "technology types stay in infrastructure", c -> in(c, "domain", "application", "controller"), c -> deps(c, t -> prefixed(t, "technology.types")));
        rule("LAY-9", "contract.types", "message contract types stay out of domain and application", c -> in(c, "domain", "application"), c -> deps(c, t -> prefixed(t, "contract.types")));
        if (ready("LAY-10", "feature.parents")) for (final String p : list("feature.parents")) {
            final int n = SlicesRuleDefinition.slices().matching(one("root") + "." + p + ".(*)..").should().beFreeOfCycles().evaluate(all).getFailureReport().getDetails().size();
            System.out.printf("%-7s cycles=%d  between features of %s%n", "LAY-10", n, p);
        }
        rule("LAY-11", "domain.shared domain.internal", "shared domain does not depend on features", c -> in(c, "domain.shared"), c -> deps(c, t -> in(t, "domain.internal")));

        rule("APP-1", "bean.annotations usecase.name", "use case injects no other use case", appBean, c -> join(c.getFields().stream().map(JavaField::getRawType).filter(useCase).map(JavaClass::getSimpleName)));
        rule("APP-2", "bean.annotations transactional.annotation", "use case is transactional and rolls back on every exception", appBean, c -> {
            final var tx = c.tryGetAnnotationOfType(one("transactional.annotation"));
            if (tx.isEmpty()) return "not transactional";
            final Object rf = tx.get().get("rollbackFor").orElse(null);
            return rf instanceof Object[] o && Arrays.stream(o).anyMatch(x -> ((JavaClass) x).getName().equals("java.lang.Exception")) ? null : "no rollbackFor";
        });
        rule("APP-3", "bean.annotations usecase.name", "use case bean implements a use case interface", appBean, c -> c.getRawInterfaces().stream().anyMatch(useCase) ? null : "");
        rule("APP-4", "usecase.name", "use case signatures expose only application and JDK types", useCase, c -> join(c.getMethods().stream().flatMap(m -> Stream.concat(m.getAllInvolvedRawTypes().stream(), m.getThrowsClause().getTypes().stream())).filter(t -> !t.isPrimitive() && !t.isArray() && !t.getName().startsWith("java.") && !in(t, "application")).map(JavaClass::getSimpleName)));
        rule("APP-5", "application application.exception.kind", "application exceptions are all checked, or all unchecked", appException, c -> c.isAssignableTo(RuntimeException.class) == one("application.exception.kind").equals("unchecked") ? null : "");
        rule("APP-6", "transaction.annotations", "transactions start only in the application layer", c -> in(c, "domain", "infrastructure", "controller"), c -> ann(c, "transaction.annotations") || c.getMethods().stream().anyMatch(m -> ann(m, "transaction.annotations")) ? "" : null);
        rule("APP-7", "dto.name", "DTO depends on no domain and no serialization type", dto, c -> deps(c, t -> in(t, "domain") || prefixed(t, "serialization.types")));
        rule("APP-8", "dto.name", "DTO is immutable", dto, c -> c.getFields().stream().anyMatch(f -> !is(f, JavaModifier.STATIC) && !is(f, JavaModifier.FINAL)) ? "" : null);
        rule("EXC-2", "application", "application exception holds no cause and no inner type", appException, c -> join(Stream.concat(
                c.getConstructors().stream().flatMap(k -> k.getRawParameterTypes().stream()).filter(t -> t.isAssignableTo(Throwable.class)),
                c.getFields().stream().map(JavaField::getRawType).filter(t -> !t.isPrimitive() && !t.isArray() && !t.getName().startsWith("java.") && !in(t, "application"))).map(JavaClass::getSimpleName)));
        rule("EXC-6", "domain domain.exception.kind", "domain exceptions are checked, so the compiler makes the use case handle them", c -> in(c, "domain") && c.isAssignableTo(Throwable.class), c -> c.isAssignableTo(RuntimeException.class) == one("domain.exception.kind").equals("unchecked") ? null : "");
        rule("EXC-7", "controller application", "a caller of a use case catches only application exceptions, or everything", c -> in(c, "controller", "infrastructure.driving") && useCaseTries(c).findAny().isPresent(), c -> join(useCaseTries(c).flatMap(b -> b.getCaughtThrowables().stream()).filter(t -> !in(t, "application") && !t.getName().matches("java.lang.(Exception|RuntimeException|Throwable)")).map(JavaClass::getSimpleName)));
        // The compiler adds MatchException to exhaustive switches.
        rule("EXC-8", "bean.annotations", "use case creates only application exceptions", appBean, c -> join(Stream.concat(c.getConstructorCallsFromSelf().stream().map(k -> k.getTargetOwner()), c.getConstructorReferencesFromSelf().stream().map(k -> k.getTargetOwner())).filter(t -> t.isAssignableTo(Throwable.class) && !in(t, "application") && !t.getName().equals("java.lang.MatchException")).map(JavaClass::getSimpleName)));

        rule("DOM-1", "entity.annotation", "entity has the agreed base class, schema and hidden no-arg constructor", entity, c -> {
            final List<String> l = new ArrayList<>();
            if (!one("entity.base").isEmpty() && !sub(c, "entity.base")) l.add("base");
            if (!one("entity.schema").isEmpty()) {
                final var table = c.tryGetAnnotationOfType(one("table.annotation"));
                if (table.isEmpty() || !one("entity.schema").equals(table.get().get("schema").orElse(""))) l.add("schema");
            }
            if (c.getConstructors().stream().noneMatch(k -> k.getRawParameterTypes().isEmpty() && !pub(k))) l.add("no-arg");
            return join(l.stream());
        });
        rule("DOM-2", "entity.annotation enumerated.annotation", "enum column is stored by name", c -> entity.test(c) && c.getFields().stream().anyMatch(f -> f.getRawType().isEnum() && !is(f, JavaModifier.STATIC)), c -> join(c.getFields().stream().filter(f -> f.getRawType().isEnum() && !is(f, JavaModifier.STATIC)).filter(f -> f.getAnnotations().stream().noneMatch(a -> a.getRawType().getName().equals(one("enumerated.annotation")) && a.get("value").map(Object::toString).orElse("").contains("STRING"))).map(JavaField::getName)));
        rule("DOM-4", "identifier.base", "identifier is built through a factory method, never a public constructor", c -> sub(c, "identifier.base"), c -> {
            final List<String> l = new ArrayList<>();
            if (!one("embeddable.annotation").isEmpty() && !ann(c, "embeddable.annotation")) l.add("not embeddable");
            if (c.getMethods().stream().noneMatch(m -> is(m, JavaModifier.STATIC) && m.getRawReturnType().equals(c))) l.add("no factory method");
            if (c.getConstructors().stream().anyMatch(k -> pub(k))) l.add("public constructor");
            return join(l.stream());
        });
        rule("DOM-5", "entity.annotation", "entity has no public setter", entity, c -> join(c.getMethods().stream().filter(m -> pub(m) && m.getName().matches("set[A-Z].*")).map(JavaMethod::getName)));
        rule("DOM-6", "entity.annotation", "entity has no public constructor", entity, c -> c.getConstructors().stream().anyMatch(k -> pub(k)) ? "" : null);
        rule("DOM-7", "entity.annotation repository.name", "entity uses no repository", entity, c -> deps(c, repo));
        rule("DOM-8", "entity.annotation", "entity does not hand out its own collection", c -> entity.test(c) && c.getMethods().stream().anyMatch(m -> collection(m)), c -> join(c.getMethods().stream().filter(m -> collection(m) && m.getMethodCallsFromSelf().stream().noneMatch(k -> k.getName().matches("unmodifiable.*|copyOf|toList|collect"))).map(JavaMethod::getName)));
        rule("DOM-9", "logger.types", "domain does not log", c -> in(c, "domain"), c -> c.getFields().stream().anyMatch(f -> list("logger.types").contains(f.getRawType().getName())) ? "" : null);
        rule("DOM-10", "versioned.fields", "versioned entity is append-only", c -> entity.test(c) && c.getFields().stream().anyMatch(f -> f.getName().matches(one("versioned.fields"))), c -> c.getConstructors().stream().anyMatch(k -> pub(k)) || c.getMethods().stream().anyMatch(m -> m.getName().startsWith("set") && !is(m, JavaModifier.PRIVATE)) ? "" : null);
        rule("DOM-11", "entity.annotation state.setter", "state is written only from the entity's own package", c -> entity.test(c) && c.getMethods().stream().anyMatch(m -> m.getName().matches(one("state.setter"))), c -> join(c.getMethods().stream().filter(m -> m.getName().matches(one("state.setter"))).flatMap(m -> m.getCallsOfSelf().stream()).map(k -> k.getOriginOwner()).filter(o -> !(o.getPackageName() + ".").startsWith(c.getPackageName() + ".")).map(JavaClass::getSimpleName)));
        rule("DOM-12", "telemetry.types", "domain does not use telemetry", c -> in(c, "domain"), c -> deps(c, t -> prefixed(t, "telemetry.types")));

        rule("AGG-1", "root.annotation part.annotation", "every entity is marked as an aggregate root or as part of one", entity, c -> ann(c, "root.annotation") != ann(c, "part.annotation") ? null : "");
        rule("AGG-2", "entity.annotation", "an aggregate refers to another by identifier", entity, c -> join(state(c).filter(f -> f.getAllInvolvedRawTypes().stream().anyMatch(t -> root(t) && !t.equals(c))
                && !(part(c) && state(f.getRawType()).anyMatch(b -> b.getAllInvolvedRawTypes().contains(c)))).map(f -> f.getName() + ":" + f.getAllInvolvedRawTypes().stream().filter(GuardrailProbe::root).map(JavaClass::getSimpleName).findFirst().get())));
        rule("AGG-3", "repository.name root.annotation", "a repository exists only for an aggregate root", c -> repo.test(c) && managed(c).isPresent(), c -> root(managed(c).get()) ? null : managed(c).get().getSimpleName());
        rule("AGG-4", "repository.name write.methods", "a repository writes only its own root", c -> repo.test(c) && managed(c).isPresent(), c -> {
            final JavaClass own = managed(c).get();
            final Stream<String> saved = c.getMethods().stream().filter(m -> write(m.getName()) && !m.getName().contains("By")).filter(m -> m.getParameterTypes().stream().flatMap(t -> t.getAllInvolvedRawTypes().stream()).anyMatch(t -> entity(t) && !t.equals(own))).map(JavaMethod::getName);
            final Stream<String> queried = c.getMethods().stream().filter(m -> ann(m, "modifying.annotation")).filter(m -> m.getAnnotations().stream().filter(a -> a.getRawType().getName().equals(one("query.annotation"))).map(a -> String.valueOf(a.get("value").orElse(""))).anyMatch(q -> {
                final var target = java.util.regex.Pattern.compile("(?i)^\\s*(?:update|delete\\s+from|delete|insert\\s+into|truncate\\s+table)\\s+(?:\\w+\\.)?`?(\\w+)").matcher(q);
                final String table = own.getAnnotations().stream().filter(a -> a.getRawType().getName().equals(one("table.annotation"))).map(a -> String.valueOf(a.get("name").orElse(""))).findFirst().orElse("");
                return !target.find() || !(target.group(1).equals(own.getSimpleName()) || target.group(1).equalsIgnoreCase(table));
            })).map(JavaMethod::getName);
            return join(Stream.concat(saved, queried));
        });
        rule("AGG-5", "repository.name", "a repository returns no other aggregate than its own", c -> repo.test(c) && managed(c).isPresent() && !named(c, "readonly.repository.name"), c -> join(c.getMethods().stream().filter(m -> m.getReturnType().getAllInvolvedRawTypes().stream().anyMatch(t -> entity(t) && !t.equals(managed(c).get()))).map(JavaMethod::getName)));
        rule("AGG-6", "collection.annotations limit.annotation", "a collection in an aggregate declares its maximum size", c -> entity(c) && state(c).anyMatch(f -> ann(f, "collection.annotations")), c -> join(state(c).filter(f -> ann(f, "collection.annotations") && f.getAnnotations().stream().noneMatch(a -> a.getRawType().getName().equals(one("limit.annotation")) && a.getProperties().containsKey("max") && !a.get("max").get().equals(Integer.MAX_VALUE))).map(JavaField::getName)));
        rule("AGG-7", "repository.name", "items with their own repository are not also held in a collection", c -> entity(c) && state(c).anyMatch(GuardrailProbe::many), c -> join(state(c).filter(f -> many(f) && f.getAllInvolvedRawTypes().stream().anyMatch(GuardrailProbe::hasRepository)).map(JavaField::getName)));
        rule("AGG-8", "bean.annotations write.methods", "one use case method writes one kind of aggregate", c -> appBean.test(c) && c.getMethods().stream().anyMatch(m -> pub(m) && !written(m).isEmpty()), c -> join(c.getMethods().stream().filter(m -> pub(m) && !family(written(m))).map(m -> m.getName() + ":" + String.join("+", written(m)))));
        rule("AGG-9", "entity.annotation", "a part is created only next to its root", c -> part(c) && !c.getModifiers().contains(JavaModifier.ABSTRACT), c -> join(c.getConstructors().stream().flatMap(k -> k.getCallsOfSelf().stream()).map(k -> k.getOriginOwner()).filter(o -> !o.getPackageName().equals(c.getPackageName())).map(JavaClass::getSimpleName)));
        rule("AGG-10", "readonly.repository.name writing.repository.types", "a read-only repository offers no writes", c -> repo.test(c) && named(c, "readonly.repository.name"), c -> join(c.getAllRawInterfaces().stream().filter(i -> list("writing.repository.types").contains(i.getName())).map(JavaClass::getSimpleName)));
        rule("AGG-11", "repository.name", "nobody loads a whole table to filter it in memory", c -> in(c, "domain", "application") && !repo.test(c) && c.getMethodCallsFromSelf().stream().anyMatch(k -> repository(k.getTargetOwner())), c -> join(c.getMethodCallsFromSelf().stream().filter(k -> repository(k.getTargetOwner()) && k.getName().equals("findAll") && k.getTarget().getRawParameterTypes().isEmpty()).map(k -> k.getTargetOwner().getSimpleName())));
        rule("AGG-12", "entity.annotation", "a part belongs to one kind of root", c -> part(c) && !c.getModifiers().contains(JavaModifier.ABSTRACT), c -> { final List<String> o = all.stream().filter(x -> root(x) && state(x).anyMatch(f -> f.getAllInvolvedRawTypes().contains(c))).map(JavaClass::getSimpleName).sorted().toList(); return o.size() > 1 ? String.join("+", o) : null; });

        rule("DOM-13", "value.annotations", "a value object does not change and is compared by value", GuardrailProbe::value, c -> {
            final List<String> l = new ArrayList<>();
            if (c.getMethods().stream().anyMatch(m -> !is(m, JavaModifier.PRIVATE) && m.getFieldAccesses().stream().anyMatch(a -> a.getAccessType() == JavaFieldAccess.AccessType.SET && a.getTargetOwner().equals(c)))) l.add("changes");
            if (!c.isRecord() && c.getAllMethods().stream().noneMatch(m -> m.getName().equals("equals") && !m.getOwner().getName().equals("java.lang.Object"))) l.add("no equals");
            return join(l.stream());
        });
        rule("DOM-14", "value.annotations", "a value object holds no entity", GuardrailProbe::value, c -> join(state(c).filter(f -> f.getAllInvolvedRawTypes().stream().anyMatch(GuardrailProbe::entity)).map(JavaField::getName)));
        rule("DOM-15", "entity.annotation", "an identifier in an entity has its own type", c -> entity(c) && state(c).anyMatch(f -> f.getName().matches("(.*I|i)d(entifier)?") || sub(f.getRawType(), "identifier.base")), c -> join(state(c).filter(f -> f.getName().matches("(.*I|i)dentifier|.+Id") && f.getRawType().getName().matches("java.lang.(String|Long|Integer)|long|int")).map(JavaField::getName)));
        rule("DOM-16", "entity.annotation database.id.method", "the database id stays inside persistence", c -> in(c, "domain", "application") && !entity(c) && !c.getSimpleName().matches(".*Repository(Impl)?") && c.getDirectDependenciesFromSelf().stream().anyMatch(d -> entity(d.getTargetClass())), c -> join(Stream.concat(c.getMethodCallsFromSelf().stream(), c.getMethodReferencesFromSelf().stream()).filter(k -> k.getName().equals(one("database.id.method")) && (entity(k.getTargetOwner()) || k.getTargetOwner().getName().equals(one("entity.base")))).map(k -> k.getTargetOwner().getSimpleName())));
        rule("DOM-17", "id.annotation", "hashCode of an entity does not use the generated id", c -> (entity(c) || c.getName().equals(one("entity.base"))) && c.tryGetMethod("hashCode").isPresent(), c -> c.getMethod("hashCode").getFieldAccesses().stream().anyMatch(a -> a.getTarget().resolveMember().filter(f -> ann(f, "id.annotation")).isPresent()) ? "" : null);
        rule("DOM-18", "domain", "the domain is told the time, it does not read the clock", c -> in(c, "domain"), c -> join(c.getMethodCallsFromSelf().stream().filter(k -> k.getTargetOwner().getPackageName().equals("java.time") && k.getName().equals("now") && k.getTarget().getRawParameterTypes().stream().noneMatch(t -> t.getName().equals("java.time.Clock"))).map(k -> "line " + k.getLineNumber())));
        rule("DOM-19", "factory.name write.methods", "a factory creates, it does not save", c -> in(c, "domain") && named(c, "factory.name") && !c.isInterface(), c -> join(c.getMethodCallsFromSelf().stream().filter(k -> repository(k.getTargetOwner()) && write(k.getName())).map(k -> k.getTargetOwner().getSimpleName())));
        rule("DOM-20", "domain", "one domain name means one thing", c -> in(c, "domain") && !c.isNestedClass() && !c.getSimpleName().equals("package-info"), c -> join(all.stream().filter(o -> in(o, "domain") && !o.isNestedClass() && !o.equals(c) && o.getSimpleName().equals(c.getSimpleName())).map(o -> "also in " + o.getPackageName().replace(one("root") + ".", ""))));
        rule("DOM-21", "repository.name", "a repository says when nothing was found: single results are Optional", repo, c -> join(c.getMethods().stream().filter(m -> !write(m.getName()) && !m.getRawReturnType().isPrimitive() && !m.getRawReturnType().getName().matches("java\\.util\\..*|org\\.springframework\\.data\\..*")).filter(m -> !is(m, JavaModifier.SYNTHETIC) && !m.getName().startsWith("lambda$")).map(JavaMethod::getName)));
        rule("DOM-22", "identity.annotation", "an entity states what identifies it", entity, c -> c.getAllFields().stream().anyMatch(f -> ann(f, "identity.annotation")) ? null : "");
        rule("DOM-23", "association.annotations", "associations are loaded lazily", c -> entity(c) && state(c).anyMatch(f -> ann(f, "association.annotations")), c -> join(state(c).filter(f -> f.getAnnotations().stream().filter(a -> list("association.annotations").contains(a.getRawType().getName())).anyMatch(a -> { final String fetch = String.valueOf(a.getProperties().getOrDefault("fetch", "")); return a.getRawType().getSimpleName().endsWith("ToOne") ? !fetch.contains("LAZY") : fetch.contains("EAGER"); })).map(JavaField::getName)));

        rule("EVT-1", "event.base event.name event.package", "event has the agreed name and package, a no-arg constructor and a plain payload", event, c -> {
            final List<String> l = new ArrayList<>();
            if (!named(c, "event.name") || !c.getPackageName().endsWith("." + one("event.package"))) l.add("name or package");
            if (c.getConstructors().stream().noneMatch(k -> k.getRawParameterTypes().isEmpty())) l.add("no-arg");
            c.getFields().stream().map(JavaField::getRawType).filter(t -> !t.isPrimitive() && !t.isArray() && !t.getName().startsWith("java.") && !t.isEnum()).forEach(t -> l.add(t.getSimpleName()));
            return join(l.stream());
        });
        rule("EVT-2", "event.publisher", "only the domain publishes domain events", c -> c.getDirectDependenciesFromSelf().stream().anyMatch(d -> d.getTargetClass().getName().equals(one("event.publisher"))), c -> in(c, "domain") ? null : "");
        rule("EVT-3", "event.handler.base event.handler.name", "event handler has the agreed name and lives in infrastructure", handler, c -> named(c, "event.handler.name") && in(c, "infrastructure") ? null : "");
        rule("EVT-4", "event.handler.base event.registrar", "event handler is registered", handler, c -> c.getDirectDependenciesToSelf().stream().anyMatch(d -> d.getOriginClass().getName().equals(one("event.registrar"))) ? null : "");
        rule("EVT-5", "entity.annotation transition.method publish.method", "every state transition publishes an event", c -> entity.test(c) && c.getMethods().stream().anyMatch(m -> m.getName().matches(one("transition.method"))), c -> join(c.getMethods().stream().filter(m -> m.getName().matches(one("transition.method")) && m.getMethodCallsFromSelf().stream().noneMatch(k -> k.getName().matches(one("publish.method")))).map(JavaMethod::getName)));

        rule("ADP-1", "repository.name controller", "driving adapters use no repository", c -> in(c, "controller", "infrastructure.driving") && !handler.test(c), c -> deps(c, repo));
        rule("ADP-2", "adapter.forbidden.name", "adapter is named for its technology", c -> in(c, "infrastructure") && c.getRawInterfaces().stream().anyMatch(i -> in(i, "domain")), c -> named(c, "adapter.forbidden.name") ? "" : null);
        rule("ADP-3", "scheduled.annotation scheduling", "scheduled methods live in the scheduling packages", scheduled, c -> in(c, "scheduling") ? null : "");
        rule("ADP-4", "scheduled.annotation", "scheduled method contains a catch-all", scheduled, c -> join(c.getMethods().stream().filter(m -> ann(m, "scheduled.annotation") && m.getTryCatchBlocks().stream().noneMatch(b -> b.getCaughtThrowables().stream().anyMatch(x -> x.getName().matches("java.lang.(Exception|Throwable)")))).map(JavaMethod::getName)));
        rule("ADP-5", "blocking.methods", "blocking wait is given a timeout", c -> c.getMethodCallsFromSelf().stream().anyMatch(k -> list("blocking.methods").contains(k.getName())), c -> join(c.getMethodCallsFromSelf().stream().filter(k -> list("blocking.methods").contains(k.getName()) && k.getTarget().getRawParameterTypes().isEmpty()).map(k -> "line " + k.getLineNumber())));
        rule("ADP-6", "serializer.types serializer.factory", "serializer is configured in one place", c -> c.getConstructorCallsFromSelf().stream().anyMatch(k -> list("serializer.types").contains(k.getTargetOwner().getName())), c -> c.getName().equals(one("serializer.factory")) ? null : "");
        rule("ADP-7", "bean.annotations", "bean has exactly one constructor", c -> !c.isAnnotation() && (ann(c, "bean.annotations") || endpoint.test(c)), c -> c.getConstructors().size() == 1 ? null : "");
        rule("API-1", "rest.annotation generated", "REST controller implements a generated interface", c -> ann(c, "rest.annotation"), c -> c.getRawInterfaces().stream().anyMatch(i -> in(i, "generated")) ? null : "");
        rule("API-2", "endpoint.annotations tracing.annotation", "endpoint is traced", endpoint, c -> join(c.getMethods().stream().filter(m -> pub(m) && !is(m, JavaModifier.STATIC) && !ann(m, "tracing.annotation")).map(JavaMethod::getName)));
        rule("CNV-1", "converter.name", "converter is stateless: static methods, private constructor", converter, c -> c.getConstructors().stream().anyMatch(k -> !is(k, JavaModifier.PRIVATE)) ? "constructor" : c.getMethods().stream().anyMatch(m -> !is(m, JavaModifier.STATIC)) ? "instance method" : null);
        rule("CNV-2", "converter.name converter.forbidden.name", "converter only converts: no repository, service or use case", converter, c -> deps(c, t -> named(t, "converter.forbidden.name")));
    }
}
