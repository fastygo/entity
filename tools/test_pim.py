"""Additive Entity v3 keys: uniqueWith, attributeSets and variantAxes."""

import hashlib
import os
import json
import subprocess
from copy import deepcopy

from entity import ROOT, canonical, check, ddl, fingerprint, load, normalized, record, validate

PIM = ROOT / "examples/v3/pim"
FROZEN = load(ROOT / "v3/conformance/frozen-fingerprints.json")


def horeca_fingerprint(app):
    """Canonical v3 fingerprint without schema validation.

    The frozen starter-horeca model predates the enum `options` spelling, so the
    current validator rejects it; its canonical bytes are still the frozen identity.
    """
    doc = deepcopy(app)
    doc.pop("$schema", None)
    for c in doc["collections"]:
        c.pop("title", None)
        for key in ("timestamps", "versioned", "singleton", "indexes"):
            if not c.get(key):
                c.pop(key, None)
        for index in c.get("indexes", []):
            if not index.get("unique"):
                index.pop("unique", None)
        if "indexes" in c:
            c["indexes"].sort(key=lambda index: index["fields"])
        for f in c["fields"]:
            f.pop("title", None)
            if "options" in f:
                f["options"].sort(key=lambda o: o["value"])
            for key in ("required", "nullable", "unique", "minLength"):
                if not f.get(key):
                    f.pop(key, None)
            for option in f.get("options", []):
                option.pop("label", None)
        c["fields"].sort(key=lambda f: f["name"])
    doc["collections"].sort(key=lambda c: c["name"])
    return "3:" + hashlib.sha256(canonical(doc)).hexdigest()


def run(interop, reject, engines, database):
    # 1. Existing fixtures keep their frozen fingerprints.
    for case in FROZEN["models"]:
        path = ROOT / case["model"]
        check(fingerprint(load(path)) == case["fingerprint"], "fingerprint drift " + case["model"])
        if interop:
            out = subprocess.run(
                ["node", ROOT / "interop/fingerprint.ts"],
                input=canonical(load(path)),
                check=True,
                capture_output=True,
            )
            check(out.stdout.decode().strip() == case["fingerprint"], "TS fingerprint drift " + case["model"])
    horeca = FROZEN["starterHoreca"]["fingerprint"]
    check(horeca.startswith("3:2fff") and horeca.endswith("dc0d"), horeca)
    external = os.environ.get("ENTITY_HORECA_MODEL")
    if external:
        check(horeca_fingerprint(load(external)) == horeca, "starter-horeca fingerprint drift")

    catalog = load(PIM / "catalog.entity.json")
    fleet = load(PIM / "fleet.entity.json")

    # 2. Empty new keys equal absent keys.
    for app in (catalog, fleet):
        base = deepcopy(app)
        for c in base["collections"]:
            c.pop("attributeSets", None)
            c.pop("variantAxes", None)
            c.pop("attributeSetField", None)
            c.pop("attributesField", None)
            for f in c["fields"]:
                f.pop("uniqueWith", None)
        empty = deepcopy(base)
        for c in empty["collections"]:
            c["attributeSets"] = []
            c["variantAxes"] = []
            for f in c["fields"]:
                f["uniqueWith"] = []
        validate(empty)
        check(fingerprint(empty) == fingerprint(base), "empty keys changed fingerprint " + app["name"])
        if interop:
            prints = []
            for doc in (base, empty):
                out = subprocess.run(
                    ["node", ROOT / "interop/fingerprint.ts"],
                    input=canonical(doc),
                    check=True,
                    capture_output=True,
                )
                prints.append(out.stdout.decode().strip())
            check(prints[0] == prints[1] == fingerprint(base), "TS empty key drift")
        # false unique stays absent, as before
        falsy = deepcopy(base)
        falsy["collections"][0]["fields"][0]["unique"] = False
        check(fingerprint(falsy) == fingerprint(base), "false unique drift")

    # 3. New keys validate, change identity, and reach SQL.
    for app in (catalog, fleet):
        validate(app)
        stripped = deepcopy(app)
        for c in stripped["collections"]:
            c.pop("attributeSets", None)
            c.pop("variantAxes", None)
            c.pop("attributeSetField", None)
            c.pop("attributesField", None)
            for f in c["fields"]:
                f.pop("uniqueWith", None)
        check(fingerprint(app) != fingerprint(stripped), "new keys ignored by fingerprint")
        if interop:
            out = subprocess.run(
                ["node", ROOT / "interop/fingerprint.ts"],
                input=canonical(app),
                check=True,
                capture_output=True,
            )
            check(out.stdout.decode().strip() == fingerprint(app), "TS fingerprint drift " + app["name"])
        # declaration order of attribute sets and attributes is not semantic
        shuffled = deepcopy(app)
        for c in shuffled["collections"]:
            if "attributeSets" in c:
                c["attributeSets"].reverse()
                for s in c["attributeSets"]:
                    s["attributes"].reverse()
        check(fingerprint(shuffled) == fingerprint(app), "attribute declaration order drift")
        for engine in engines:
            sql = ddl(app, engine)
            check("UNIQUE" in sql, "uniqueWith produced no unique index")
            with database(app, engine) as db:
                pass

    # uniqueWith order is semantic, like compound indexes.
    swapped = deepcopy(catalog)
    sku = next(f for f in swapped["collections"][0]["fields"] if f["name"] == "sku")
    sku["uniqueWith"] = ["tenant", "title"]
    other = deepcopy(swapped)
    next(f for f in other["collections"][0]["fields"] if f["name"] == "sku")["uniqueWith"] = ["title", "tenant"]
    check(fingerprint(swapped) != fingerprint(other), "lost uniqueWith order")

    # axis order is semantic
    axes = deepcopy(catalog)
    axes["collections"][0]["variantAxes"] = ["size", "color"]
    check(fingerprint(axes) != fingerprint(catalog), "lost variantAxes order")

    # 4. Broken models are rejected.
    def mutate(app, fn):
        doc = deepcopy(app)
        fn(doc)
        return doc

    def products(doc):
        return doc["collections"][0]

    def field(doc, name):
        return next(f for f in products(doc)["fields"] if f["name"] == name)

    bad = []
    bad.append(mutate(catalog, lambda d: field(d, "sku").update(uniqueWith=["missing"])))
    bad.append(mutate(catalog, lambda d: field(d, "sku").update(uniqueWith=["sku"])))
    bad.append(mutate(catalog, lambda d: field(d, "sku").update(uniqueWith=["tenant", "tenant"])))
    bad.append(mutate(catalog, lambda d: field(d, "sku").update(uniqueWith=["attributes"])))
    bad.append(mutate(catalog, lambda d: field(d, "sku").update(uniqueWith="tenant")))
    bad.append(mutate(catalog, lambda d: field(d, "sku").update(unique=True)))
    bad.append(mutate(catalog, lambda d: field(d, "attributes").update(uniqueWith=["sku"])))
    # duplicate of an explicit unique index
    bad.append(mutate(catalog, lambda d: products(d).update(indexes=[{"fields": ["sku", "tenant"], "unique": True}])))
    # attribute set rules
    bad.append(mutate(catalog, lambda d: products(d)["attributeSets"].append(deepcopy(products(d)["attributeSets"][0]))))
    bad.append(mutate(catalog, lambda d: products(d)["attributeSets"][0]["attributes"].append({"name": "color", "type": "string"})))
    bad.append(mutate(catalog, lambda d: products(d)["attributeSets"][0]["attributes"].append({"name": "link", "type": "belongsTo"})))
    bad.append(mutate(catalog, lambda d: products(d)["attributeSets"][0]["attributes"].append({"name": "blob", "type": "json"})))
    bad.append(mutate(catalog, lambda d: products(d)["attributeSets"][0]["attributes"][1].update(required=True, default="m")))
    bad.append(mutate(catalog, lambda d: products(d).pop("attributesField")))
    bad.append(mutate(catalog, lambda d: products(d).update(attributesField="title")))
    bad.append(mutate(catalog, lambda d: products(d).update(attributeSetField="missing")))
    bad.append(mutate(catalog, lambda d: products(d).update(attributeSetField="attributes")))
    bad.append(mutate(catalog, lambda d: products(d).update(attributesField="missing")))
    # same attribute name with different types across sets
    bad.append(mutate(catalog, lambda d: products(d)["attributeSets"][1]["attributes"].append({"name": "color", "type": "string"})))
    # axes
    bad.append(mutate(catalog, lambda d: products(d).update(variantAxes=["missing"])))
    bad.append(mutate(catalog, lambda d: products(d).update(variantAxes=["color", "color"])))
    bad.append(mutate(catalog, lambda d: products(d).update(variantAxes=["attributes"])))
    # binding keys without sets
    bad.append(mutate(catalog, lambda d: (products(d).pop("attributeSets"), products(d).pop("variantAxes"))))
    for doc in bad:
        reject(validate, doc)

    # 5. Record values of typed attributes.
    tenant = "01ARZ3NDEKTSV4RRFFQ69G5FAV"
    good = {
        "tenantId": tenant,
        "sku": "A-1",
        "title": "Shirt",
        "family": "apparel",
        "attributes": {"color": "red", "size": "m"},
    }
    check(record(catalog, "products", good, "create")["attributes"] == {"color": "red", "size": "m"}, "attributes create")
    reject(record, catalog, "products", {**good, "attributes": {"color": "red"}}, "create")
    reject(record, catalog, "products", {**good, "attributes": {"color": "green", "size": "m"}}, "create")
    reject(record, catalog, "products", {**good, "attributes": {"color": "red", "size": "m", "weightKg": "1.000"}}, "create")
    reject(record, catalog, "products", {**good, "family": "unknown"}, "create")
    grocery = {**good, "family": "grocery", "attributes": {"weightKg": "1.250", "organic": True}}
    record(catalog, "products", grocery, "create")
    reject(record, catalog, "products", {**grocery, "attributes": {"weightKg": "1.25"}}, "create")
    # patch validates supplied attribute values but not completeness
    record(catalog, "products", {"attributes": {"color": "blue"}}, "patch")
    reject(record, catalog, "products", {"attributes": {"color": "green"}}, "patch")

    conformance_fixes(interop, reject, engines, database)

    print("OK additive uniqueWith, attributeSets and variantAxes; frozen fingerprints unchanged")


def conformance_fixes(interop, reject, engines, database):
    """Selector, attribute defaults, self references and empty-string uniqueness."""
    import sqlite3

    def model(selector_type="string"):
        selector = {"name": "kind", "type": selector_type, "nullable": True}
        if selector_type == "enum":
            selector["options"] = [{"value": "main"}, {"value": "plain"}]
        return {
            "version": 3,
            "name": "attributeDefaults",
            "collections": [
                {
                    "name": "items",
                    "idStrategy": "integer",
                    "fields": [
                        selector,
                        {"name": "details", "type": "json", "nullable": True},
                        {
                            "name": "owner",
                            "type": "belongsTo",
                            "target": "items",
                            "foreignKey": "ownerId",
                            "onDelete": "restrict",
                            "nullable": True,
                            "uniqueWith": ["code"],
                        },
                        {"name": "code", "type": "string", "nullable": True},
                        {"name": "alias", "type": "string", "nullable": True, "uniqueWith": ["ownerId"]},
                    ],
                    "attributeSets": [
                        {
                            "name": "main",
                            "attributes": [
                                {"name": "label", "type": "string", "required": True},
                                {"name": "active", "type": "boolean", "default": True},
                                {"name": "count", "type": "integer", "default": 0},
                                {"name": "note", "type": "string", "nullable": True, "default": None},
                            ],
                        },
                        {
                            "name": "plain",
                            "attributes": [{"name": "flag", "type": "boolean", "default": False}],
                        },
                    ],
                    "attributeSetField": "kind",
                    "attributesField": "details",
                }
            ],
        }

    def must_select(app, data):
        try:
            record(app, "items", data, "create")
        except ValueError as e:
            check(str(e) == "attribute set must be selected", f"unexpected error: {e}")
            return
        raise AssertionError(f"accepted create without attribute set: {data}")

    for selector_type in ("string", "enum"):
        app = model(selector_type)
        validate(app)
        for data in (
            {"kind": None},
            {},
            {"kind": None, "details": None},
            {"kind": None, "details": {}},
            {"kind": None, "details": {"label": "x"}},
        ):
            must_select(app, data)

        required = deepcopy(app)
        field = required["collections"][0]["fields"][0]
        field.pop("nullable")
        field["required"] = True
        must_select(required, {"details": None})

        defaulted = deepcopy(app)
        defaulted["collections"][0]["fields"][0]["default"] = "plain"
        created = record(defaulted, "items", {}, "create")
        check(created["kind"] == "plain" and created["details"] == {"flag": False}, created)

        # Patches without a selector keep their previous behavior.
        check(record(app, "items", {"details": {"flag": True}}, "patch") == {"details": {"flag": True}}, "patch")
        check(record(app, "items", {"code": "a"}, "patch") == {"code": "a"}, "patch without attributes")
        check(record(app, "items", {"kind": None}, "patch") == {"kind": None}, "patch null selector")
        check(record(app, "items", {"details": None}, "patch") == {"details": None}, "patch filled defaults")

        for data in ({"kind": "plain"}, {"kind": "plain", "details": None}, {"kind": "plain", "details": {}}):
            before = deepcopy(data)
            created = record(app, "items", data, "create")
            check(created["details"] == {"flag": False}, f"lost attribute defaults: {created}")
            check(data == before, "create mutated input")
        created = record(app, "items", {"kind": "main", "details": {"label": "x", "active": False}}, "create")
        check(
            created["details"] == {"label": "x", "active": False, "count": 0, "note": None},
            f"wrong attribute defaults: {created}",
        )
        reject(record, app, "items", {"kind": "main", "details": None}, "create")

        holder_default = deepcopy(app)
        holder_default["collections"][0]["fields"][1]["default"] = {}
        created = record(holder_default, "items", {"kind": "plain"}, "create")
        check(created["details"] == {"flag": False}, created)
        check(holder_default["collections"][0]["fields"][1]["default"] == {}, "changed model default")

        # Without attribute defaults, an explicit null stays null.
        plain = deepcopy(app)
        plain["collections"][0]["attributeSets"][1]["attributes"] = [{"name": "flag", "type": "boolean"}]
        check(record(plain, "items", {"kind": "plain", "details": None}, "create")["details"] is None, "null changed")

        row = {"id": 1, "kind": "plain", "details": None, "ownerId": None, "code": None, "alias": None}
        check(record(app, "items", deepcopy(row), "read") == row, "read changed record")

    single = model()
    c = single["collections"][0]
    c["attributeSets"] = c["attributeSets"][1:]
    c.pop("attributeSetField")
    check(record(single, "items", {}, "create")["details"] == {"flag": False}, "single set defaults")

    # A belongsTo field cannot declare uniqueWith on its own foreignKey.
    app = model()

    def ts(doc):
        return subprocess.run(
            ["node", ROOT / "interop/fingerprint.ts"],
            input=canonical(doc),
            check=False,
            capture_output=True,
        )

    validate(app)
    if interop:
        out = ts(app)
        check(out.returncode == 0 and out.stdout.decode().strip() == fingerprint(app), "TS rejected valid uniqueWith")
    for keys in (["owner"], ["ownerId"], ["code", "ownerId"]):
        bad = deepcopy(app)
        bad["collections"][0]["fields"][2]["uniqueWith"] = keys
        reject(validate, bad)
    if interop:
        for keys in (["owner"], ["ownerId"], ["code", "ownerId"]):
            bad = deepcopy(app)
            bad["collections"][0]["fields"][2]["uniqueWith"] = keys
            out = ts(bad)
            check(out.returncode == 1 and not out.stdout, f"TS accepted self reference {keys}")

    # Only NULL skips uniqueness. An empty string is a value.
    for domain, table in (("catalogs", "entries"), ("schedules", "slots")):
        unique = {
            "version": 3,
            "name": domain,
            "collections": [
                {
                    "name": table,
                    "idStrategy": "integer",
                    "fields": [
                        {"name": "code", "type": "string", "nullable": True, "uniqueWith": ["scope"]},
                        {"name": "scope", "type": "text", "nullable": True},
                    ],
                }
            ],
        }
        validate(unique)

        def sql(code, scope):
            def lit(v):
                return "NULL" if v is None else "'" + v + "'"

            return f'INSERT INTO "{table}" ("code", "scope") VALUES ({lit(code)}, {lit(scope)})'

        for engine in engines:
            with database(unique, engine) as db:
                def fails(code, scope):
                    db.execute("SAVEPOINT unique_with")
                    try:
                        db.execute(sql(code, scope))
                    except Exception as e:
                        db.execute("ROLLBACK TO SAVEPOINT unique_with")
                        db.execute("RELEASE SAVEPOINT unique_with")
                        if engine == "sqlite":
                            check(isinstance(e, sqlite3.IntegrityError), e)
                        else:
                            check(getattr(e, "sqlstate", None) == "23505", e)
                        return
                    raise AssertionError(f"{engine}: missing unique conflict for {(code, scope)}")

                for pair in (("", ""), ("", "a"), ("b", "")):
                    db.execute(sql(*pair))
                    fails(*pair)
                for pair in (
                    (None, "a"), (None, "a"), ("a", None), ("a", None),
                    (None, ""), (None, ""), (None, None), (None, None),
                ):
                    db.execute(sql(*pair))
                count = db.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
                check(count == 11, f"{engine}: unexpected row count {count}")
