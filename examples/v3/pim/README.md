# Additive keys: uniqueWith, attributeSets and variantAxes

Two unrelated reference models for the optional Entity v3 keys described in
[the specification](../../../v3/README.md#composite-uniqueness-typed-attributes-and-variant-axes).

| Model | Domain | Keys in use |
| --- | --- | --- |
| [catalog.entity.json](catalog.entity.json) | Product catalog | `sku` unique within `tenant`, apparel and grocery attribute sets selected by `family`, variant axes `color` and `size` |
| [fleet.entity.json](fleet.entity.json) | Fleet park and service schedule | `assetTag` unique within `depot`, `startsAt` unique within `bay`, vehicle and generator attribute sets selected by `kind`, variant axes `bodyStyle` and `engine`, field axis `bay` |

[tools/test_pim.py](../../../tools/test_pim.py) checks these models, rejects broken variants,
and compares the frozen fingerprints of the existing examples.
