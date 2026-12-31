# Entity v3 · portable data model (Release Candidate)

The identifier is `urn:smarty-cab:entity:3`. Entity v3 is a Release Candidate (pre-freeze): the URI
no longer carries `:draft`, but v3 is not frozen and not tagged `v3.0.0` until a final review.
Earlier drafts used `urn:smarty-cab:entity:3:draft`; documents with that URI are rejected.
Pin a revision and verify its checksums.
A document is a current snapshot. Connections, change history, access policies, publication,
forms, routes and public API projections are separate. A collection never grants public access.
Compose modules first, then validate the complete model. No builder or service is required.

```json
{
  "version": 3,
  "name": "catalog",
  "collections": [{
    "name": "products",
    "idStrategy": "integer",
    "fields": [{"name":"sku","type":"string","unique":true,"minLength":1}]
  }]
}
```

[CMS](../examples/v3/cms.json) · [CRM and PIM](../examples/v3/crm-pim.json) · [Reference cabinets](../examples/v3/cabinets/) · [Additive keys](../examples/v3/pim/) ·
[Type registry](field-types.json) · [ChangeSet](changeset.md) · [Conformance](../interop/README.md)

## JSON boundary

Read a single UTF-8 JSON value. Reject duplicate names at every level after decoding escapes,
unknown properties of closed objects, malformed UTF-8 and unpaired surrogates. Names are
case sensitive. Validate the original tokens before a parser can drop a duplicate or round a number.
The integer grammar is `0|-?[1-9][0-9]*`. Negative zero is invalid. Range is −9007199254740991 through 9007199254740991.
A number with a decimal point or exponent is invalid even when numerically integral.
These rules cover models, changes, records and nested JSON, including untyped documents.
Use strings for exact fractional values or larger numbers. This is a deliberate restriction of
the portable contract. The [raw wire cases](conformance/wire.json) contain strings to pass verbatim.

## Loading a model

1. Validate [application.schema.json](application.schema.json) using JSON Schema Draft 2020-12,
   including unevaluatedProperties. Reject unknown versions. Apply the semantic checks below
   before emitting or executing SQL.
2. Collect all collections before resolving references. Forward references and cycles are valid.
   Match targets exactly. Reject case-insensitive collisions within each namespace. Tables and
   generated through tables share a namespace. Field names and foreignKey names share another
   within each collection, including id, version, createdAt and updatedAt. Reserve constructor
   and prototype in both namespaces.
3. Replace each ASCII uppercase letter by underscore and its lowercase letter in SQL.
   Quote identifiers. Reject SQL names longer than 63 bytes and physical names oid or rowid.
   Thus rowId and oId map to row_id and o_id. Table prefixes pg_, sqlite_ and entity_idx_
   are reserved. The reference engine owns tables beginning with an underscore.
4. Check the format against the type registry, unique enum values, length bounds,
   scale ≤ precision, valid default values, JSON schemas and relationship targets.
   Reject required=true together with any explicit default, including null.
   Unsupported features must produce an error before changing data.

## Type and value contract

The registry describes SQLite, PostgreSQL, Rust, Go, TypeScript and Codex hints. Resolve Id from
the target collection. For nullable values use Option, a pointer or a union with null. PATCH
needs a separate absent state. A format's Codex projection overrides the base projection.
A Codex rule identifies a validation rule. The application defines visibility and resource mappings.

| Type | Semantics |
| --- | --- |
| integer | A portable integer as defined above. |
| money | Integer minor units. Specify exactly one of currency or currencyField. A currency code consists of three uppercase ASCII letters. A currencyField references a non-null enum in the same collection, either explicitly required or with a valid default. The application maintains the currency catalog and exponent. |
| decimal | Exact string with optional minus and exactly scale digits after the decimal point. Omit the point for scale zero. At most precision−scale digits before the point, excluding the single zero for values below one in magnitude. Reject extra leading zeros, negative zero and exponents. Stored as TEXT. Numeric ordering requires a decimal comparator. |
| string, text | Unicode excluding U+0000. Count code points without trimming. Default minLength is zero. format is a semantic hint. |
| boolean | JSON true or false, SQL 1 or 0. |
| date | Valid Gregorian YYYY-MM-DD, years 0001 through 9999. |
| datetime | Local wall time YYYY-MM-DDTHH:MM without a zone. |
| timestamp | UTC instant YYYY-MM-DDTHH:MM:SSZ, seconds 00–59. |
| enum | Exact option value string, excluding U+0000. A label is presentation metadata. |
| json | Portable JSON stored as compact UTF-8 JSON in TEXT with keys in canonical order. Compare decoded values. A top-level null always means SQL NULL and requires nullable=true. Nested null remains JSON null. Wrap a domain null in an object to distinguish it from SQL NULL. |

A json.schema is an inline object. Allowed Draft 2020-12 keywords are type, enum, properties,
required, additionalProperties (boolean), items, minItems, maxItems, minLength, maxLength,
minimum, maximum, pattern and format. Child schemas are objects. Reject references and other
keywords. Specify required and additionalProperties=false at each object boundary to enforce
exact keys. See the [exchange model](conformance/model.json).

### Portable constraints

- Entity integer and money fields and inline JSON schemas of type integer accept optional
  inclusive `minimum` and `maximum` in the portable integer range. Money bounds use minor units.
  Reject inverted limits and invalid defaults. Check these limits on every non-null value.
  SQL CHECKs enforce scalar bounds. SQLite checks integer storage after affinity conversion
  on every non-null integer, money and version column, even without explicit bounds.
  For example, 1.5 cannot be stored there. SQLite can convert 1.0 to integer storage.
  Validate original JSON tokens separately. JSON documents still require application validation.
- In an inline schema of type string, use at most one of `pattern` and `format`. Accept only
  the exact expressions and format names in the [portable catalog](json-constraints.json).
  Reject unlisted expressions before compiling them. This keeps matching consistent across
  regex engines. The current format is `ipv4` (four decimal octets, no extra leading zeros).
  Expand the name to its pattern for validation, reject CR and LF anywhere in constrained
  strings, and retain the original schema in the model fingerprint. Apply this recursively
  through properties and items, including when checking defaults. Treat enum values as data.
- An Entity field's own `format` remains a presentation hint. It grants no permission to render
  HTML, navigate to a URL or fetch a resource. Apply a separate publishing policy to untrusted
  links. The [example rules](../examples/v3/cabinets/README.md) illustrate this distinction.
- Sort validated decimals numerically before pagination. Use an exact comparison, including
  for values beyond 53 bits. The [reference helper](../tools/entity.py) returns a PostgreSQL
  NUMERIC cast or registers a SQLite decimal collation on the query connection.
  For nullable values specify NULLS FIRST or NULLS LAST explicitly on both engines.
  Add an ID tie-breaker for stable pagination.

## Create, patch and read

Flags default to false. User writes exclude system fields. Use the exact name, except
for belongsTo which uses foreignKey. Reject unknown keys.

| Input | Create | Patch |
| --- | --- | --- |
| Omitted | Reject if required. Otherwise take the explicit default, empty manyToMany set, or null if nullable, in that order. Reject if none applies. | Preserve the existing value. |
| Explicit null | Allowed only if nullable. | Same. |
| Present | Check type and constraints. | Validate and replace the complete value, including documents and relationship sets. |

Full reads return every field including system fields, nulls and empty sets. Enforce these
invariants on imports too. DDL is one part of validation. The implementation checks ULIDs,
calendar values, exact decimals, lengths and nested documents before writing.

## Collections and relationships

- Each collection has a table. idStrategy is explicit. The database issues positive integer IDs.
  Applications issue canonical ULIDs matching `[0-7][0-9A-HJKMNP-TV-Z]{25}` in full.
  Preserve IDs during transfer and resynchronize integer sequences after explicit imports.
- timestamps adds createdAt and updatedAt as UTC timestamps. Set both on creation,
  then update only updatedAt on writes.
- versioned adds a positive version starting at 1. Compare the expected version and increment
  it atomically. Roll back a conflicting write including relation changes. At most one write
  with the same expected version can succeed for an ID. HTTP If-Match belongs to the adapter.
- singleton permits zero or one row. A resource assembled from many settings rows is an API projection.
- belongsTo stores the target key using foreignKey. On parent deletion restrict blocks the delete,
  cascade deletes dependent rows, setNull clears the reference and requires nullable=true.
- manyToMany uses a set of IDs. through names a generated table with primary key
  (source_id, target_id). Deleting either endpoint cascades to the corresponding pairs.
  To model quantity, order or price, use an explicit collection with two belongsTo fields.
  Give it an independent ID, define deletion policies on each endpoint and store any historical
  values on that row. Add a composite unique index only when the domain forbids repeated pairs.
  Do not maintain a second generated set for the same relationship. Compare `dishes.modifierGroups`
  and `orderItemModifiers` in the [restaurant model](../examples/v3/cabinets/restaurant-pim.entity.json).
- SQLite checks every non-null integer reference (belongsTo and both sides of generated
  joins) for integer storage and the ID range 1–9007199254740991. Target existence and
  deletion policies still require foreign key enforcement.
- Self references allow graphs. A foreign key alone cannot guarantee a tree. Validate acyclicity
  for hierarchical relationships in the application, including during bulk imports.
- Indexes list logical field names in order. Use the underlying foreignKey for belongsTo.
  The database enforces uniqueness, allowing multiple NULLs. Reject JSON or manyToMany keys,
  repeated ordered column lists regardless of uniqueness, and a redundant index on a unique field.
  Explicit indexes use `entity_idx_` followed by the first 24 lowercase hex digits of SHA-256
  over canonical JSON `[sqlTable, [sqlColumns...], uniqueBoolean]`. For singleton use an empty
  column list and true. Moving unrelated declarations preserves physical names.
- Enable foreign_keys on every SQLite connection. PostgreSQL requires standard_conforming_strings=on.

## Composite uniqueness, typed attributes and variant axes

Three optional keys were added to `urn:smarty-cab:entity:3` additively. They are domain agnostic:
a product catalog, a fleet register or a schedule use the same keys. Documents that do not use
them keep their canonical bytes and fingerprint. An empty `uniqueWith`, `attributeSets` or
`variantAxes` means the same as the absent key and is removed before hashing.
[Frozen fingerprints](conformance/frozen-fingerprints.json) pin the existing examples.
The [product catalog](../examples/v3/pim/catalog.entity.json) and the
[fleet park](../examples/v3/pim/fleet.entity.json) are the reference models.

### `uniqueWith`

`unique: true` on a field keeps its meaning: the field alone is unique. `uniqueWith` lists other
fields of the same collection. The ordered key `[field, ...uniqueWith]` is unique.

```json
{"name": "sku", "type": "string", "required": true, "uniqueWith": ["tenant"]}
```

Here `sku` is unique within each `tenant`. Rules:

- Every listed name is a field of the same collection, or the `foreignKey` of a `belongsTo`
  field, as for indexes. The field itself, JSON and manyToMany fields are rejected.
  A reference by the declaring belongsTo field's own foreignKey is a reference to the
  same field and is rejected too. Another field may refer to that foreignKey.
- The declaring field is not JSON or manyToMany, and does not also set `unique: true`.
- The ordered key must not repeat another index or `uniqueWith` key, regardless of uniqueness.
- The order is semantic and stays in the fingerprint.
- The reference DDL emits a unique index named like an explicit unique index over the same
  columns. NULLs follow the database rule: rows with a NULL in the key do not conflict.
  Only NULL skips the uniqueness check. An empty string "" is a value: two rows whose keys
  have no NULL components and contain the same values conflict, including when a component
  is "". This applies to SQLite and PostgreSQL and to every component of the key.

### `attributeSets`, `attributeSetField` and `attributesField`

`attributeSets` on a collection declares named sets of typed attributes. Attribute values live
in one `json` field named by `attributesField`, as an object keyed by attribute name.
`attributeSetField` names a `string` or `enum` field whose value selects the set of a record.
With exactly one set, `attributeSetField` may be omitted.

```json
{
  "name": "products",
  "idStrategy": "ulid",
  "fields": [
    {"name": "family", "type": "string", "required": true},
    {"name": "attributes", "type": "json"}
  ],
  "attributeSets": [{
    "name": "apparel",
    "attributes": [
      {"name": "color", "type": "enum", "required": true, "options": [{"value": "red"}]},
      {"name": "size", "type": "string", "required": true}
    ]
  }],
  "attributeSetField": "family",
  "attributesField": "attributes"
}
```

An attribute has `name`, `type`, and the scalar constraints of a field of that type: `format`,
length and numeric bounds, `precision` and `scale`, `options`, `currency` for money, `nullable`,
`default` and `required`. Attribute types are string, text, integer, decimal, money, boolean,
date, datetime, timestamp and enum. Relations and JSON are not attribute types.
`required: true` with a `default` is rejected, as for fields.

- Set names are unique in the collection. Attribute names are unique in a set.
- An attribute name declared in several sets has the same type and constraints in each of them.
- `attributesField` is required with `attributeSets` and is a `json` field. Several sets require
  `attributeSetField`. Binding keys without `attributeSets` are rejected.
- Sets and attributes are sorted by name for the fingerprint. `title` and option labels are
  presentation, as for fields.

Record checks (`record`) apply to create, patch and read. The attribute object rejects unknown
attributes of the selected set and values that violate the attribute type or constraints.
Create and read reject a missing required attribute without a default. Create fills attribute
defaults. A patch checks the supplied values; when it does not carry the selector, a value is
checked against the attribute of that name in any set. Completeness after a patch is checked
on the merged row by the caller. A null attribute object is checked as an empty object.

- On create, if the collection declares attributeSetField, the selector must have a value.
  The value may come from the selector's own default. If the selector is absent or null,
  create fails with "attribute set must be selected". A patch without the selector keeps
  its previous behavior.
- On create, defaults of the selected set are written to the resulting record without
  replacing supplied values. If the attribute object is absent or null and the selected set
  declares defaults, create puts a new object containing those defaults into attributesField.
  If the selected set declares no defaults, null remains null. Patch and read do not fill
  attribute defaults.

### `variantAxes`

`variantAxes` on a collection is an ordered list of axes that distinguish variants of a record,
for example size and color. Each axis names a field of the collection, or an attribute declared
in at least one attribute set of that collection. JSON and manyToMany fields are rejected, as is
a name that is both a field and an attribute. Axes do not add uniqueness by themselves; declare
`uniqueWith` or a unique index when variants must not repeat a combination.

The fingerprint sorts attribute sets and attributes by name and keeps the order of `uniqueWith`
and `variantAxes`. Consumers that fingerprint models must apply the same removals for empty keys.

## Generated read contracts

`tools/entity.py MODEL --record-schema COLLECTION` emits a closed Draft 2020-12 schema
for full records. It resolves target IDs and system fields and embeds the allowed JSON
sub-schemas. Validate raw JSON first. Portable integer and duplicate-key restrictions apply
even inside unconstrained json values. See [native adapter coverage](../interop/README.md).

ChangeSet v3.0 changes models without destroying data: additive operations, explicit renames,
safe relaxations and presentation metadata. Destructive operations such as dropCollection,
dropField and type or idStrategy changes are reserved for v3.1 with explicit data-migration
plans and will not break v3.0 compatibility. See [fingerprint and migration rules](changeset.md).

## Compatibility

The stricter SQLite projection changes physical DDL for integer, money, version and integer
reference columns without changing the logical model fingerprint. Keep earlier installations pinned.
See the [SQLite upgrade notes](changeset.md#sqlite-integer-storage). An explicit
bound or nested assertion participates in model identity. Consumers of older RC snapshots
must upgrade their validators before accepting these keywords. Adding limits to an existing
field requires a separately reviewed migration and data audit. ChangeSet v3.0 does not infer
such a migration from a new snapshot.

See [fingerprint and migration rules](changeset.md). Existing starter databases require explicit
conversion of tag_ids, settings, UTC datetime values and legacy field descriptors. The
[starter report](../interop/starters.md) documents observed failures on pinned builds.
