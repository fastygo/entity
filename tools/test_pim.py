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

    print("OK additive uniqueWith, attributeSets and variantAxes; frozen fingerprints unchanged")
