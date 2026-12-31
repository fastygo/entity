# Entity v2

Snapshot from [smarty-cab/workspace, 3af5658](https://github.com/smarty-cab/workspace/tree/3af565858f691151285880730656c4fef08b9a16).
The file `.project/contracts/entity-2.schema.json` was transferred byte for byte.
Examples from `examples/entity-2` and vectors from `test/fixtures` are in [conformance](conformance).
The identifier remains `urn:smarty-cab:entity:2`. Opening a document does not convert it to v3.

The [v1 restrictions](../README.md#structure) and four additional types apply.
A calendar date is written as YYYY-MM-DD, and local time as YYYY-MM-DDTHH:MM without a time zone.
Boolean values are true and false in JSON, and 1 and 0 in SQLite. Enum stores the value field from options.
In the [value examples](conformance/entity2-values.json), each triple represents the input, the SQLite value, and the output.

To compute the fingerprint, recursively sort object keys as in JS, omit required properties whose value is false,
and preserve array order. Algorithm 2 first removes the top-level $schema field if it equals the expected
version URI. Algorithm 1 preserves it. Compute SHA-256 over the UTF-8 bytes of compact JSON as produced by JSON.stringify.
New bindings have the form `2:<hex>`. Check compatibility with older bindings using the
[vectors](conformance/fingerprint-entity2.json), including early v2 bindings with an explicit schema.
