# Export block registry

Emit a machine-readable `.registry.json` sidecar of a Traceable block decomposition diagram's `data-block-*` metadata. **Manual only — create a registry only when requested.**

## Trigger

Load this file when the user asks for the block metadata, ID list, registry, or traceability data behind a Traceable block decomposition diagram (see [`semantic-patterns.md` § 8](semantic-patterns.md)) as structured data rather than a picture.

This reference describes manual registry output only. SVG/PNG rasterization is a separate procedure — see [`export.md`](export.md). The two can be requested together but share no logic; treat this as independent, not an extension of that one.

## Scope

The registry captures exactly what's already authored in the source HTML's `data-block-*` attributes (defined in [`semantic-patterns.md` § 8](semantic-patterns.md)) — nothing more. It is a **projection, not a second source of truth**: every value in the JSON must trace back to an attribute value literally present in the file. This procedure never infers, summarizes, or supplements a block's record from diagram text, node position, or its own judgment.

The installed procedure below applies to Traceable block decomposition diagrams. A plain Tree diagram without `data-block-id` has no blocks to extract; see *Edge cases*. Procedure-chart registries require the upstream maintainer checkout and are not supported by this installed skill.

### Upstream-only Procedure chart extension

The `scripts/verify-procedure-chart.py --registry` command is available only in the upstream maintainer checkout that contains that script. It is not bundled with this installed skill. In that checkout, for `<svg data-diagram="procedure-chart">`, include each block's authored `data-proc-*` attributes in a nested `procedure` object (drop only the prefix). Include a separate top-level `connectors` array in document order: `id` from `data-proc-connector-id`, `kind` from `data-proc-connector`, `from` and `to` from the activity IDs, and `artifact` from `data-proc-artifact` when supplied. This includes flows, custody handoffs, and information take-offs; illustrative trace events are not blocks or connectors. Do not add these keys to ordinary Tree exports.

For installed-skill use, follow the procedure below to read Tree block attributes and produce the JSON sidecar. Do not present Procedure-chart export as available here.

## JSON schema

```json
{
  "source": "example-tree-block-decomposition.html",
  "blocks": [
    {
      "id": "PAY-001",
      "name": "Payment Gateway",
      "output": "Settled transaction record",
      "constraint": "Every transaction reaches exactly one terminal state",
      "impl": "src/payments/gateway/"
    },
    {
      "id": "PAY-001-01",
      "parent": "PAY-001",
      "name": "Card Authorization",
      "input": "Raw card details from checkout",
      "output": "Authorization token or decline",
      "constraint": "Never persists a raw card number",
      "assumption": "Runs behind the PCI-scoped boundary",
      "impl": "src/payments/authorization/"
    }
  ]
}
```

- `source` — basename of the HTML file the registry was generated from.
- `blocks` — one entry per node carrying `data-block-id`, in document order: the order the matched nodes appear in the source file, never re-sorted by parent. A tree authored row by row (every Tier 1 node, then every Tier 2 node) exports in that row order; only a tree authored depth-first exports depth-first.
- `id`, `name` — always present; every block in the pattern requires both attributes.
- `parent` — present only for non-root blocks, mirroring `data-block-parent`'s own absent-means-root convention. Omitted, never `null`, for a root block.
- `input`, `output`, `constraint`, `assumption`, `impl` — present only when the matching `data-block-*` attribute is present on that node. Omit the key entirely rather than writing an empty string.

No other keys for ordinary Tree diagrams, and no generation timestamp: the registry is meant to be regenerated on demand and diffed in version control, and a live-clock field would make two runs over identical source produce different output. Provenance and dating come from git history, not the file's own content.

## Procedure

1. Read the source HTML file.
2. Find every element carrying a `data-block-id` attribute. Nodes without it aren't part of the pattern — skip them silently, including in a diagram that mixes pattern and non-pattern Tree nodes.
3. For each matched node, read `data-block-id`, `data-block-parent`, `data-block-name`, `data-block-input`, `data-block-output`, `data-block-constraint`, `data-block-assumption`, `data-block-impl` — whichever are present. Map `data-block-name` to the JSON key `name`; map the rest by dropping the `data-block-` prefix.
4. Preserve attribute values verbatim — no trimming beyond surrounding whitespace, no case changes, no re-formatting of the `impl` path.
5. Assemble the `blocks` array in document order, as defined under *JSON schema* above.
6. Write to `<basename>.registry.json` next to the source (e.g. `example-tree-block-decomposition.html` → `example-tree-block-decomposition.registry.json`), unless the user requested another output path.

## Edge cases

- **No `data-block-id` attributes anywhere in the source**: refuse and tell the user; don't write an empty `{"blocks": []}` file. The source does not use this pattern.
- **Duplicate `data-block-id` values**: emit every matching entry in document order; don't deduplicate or pick one. Report the duplicate separately rather than silently resolving it.
- **`data-block-parent` pointing at an ID absent from the file, or a parent cycle**: emit the data exactly as authored, including the broken or cyclic reference. Report the unresolved parent or cycle separately; export mirrors the source and does not validate it.
- **Source is `assets/index.html`** (the gallery): refuse, same as the SVG/PNG path — ask which specific diagram file.
- **Registry output requested alongside SVG or PNG export**: independent outputs — produce the registry JSON in addition to whichever raster/vector format was requested. Registry output has no interaction with image scale; it produces no image.

## What this never does

- Validates ID uniqueness, parent resolution, or cycles. This installed skill does not bundle a registry validator.
- Correlates a block's metadata against its drawn position or connector geometry. Out of scope for the registry entirely, not just deferred — the JSON is a metadata projection, not a geometry audit.
- Writes a generation timestamp, tool version, or any inferred metadata. Procedure extensions use the authored attributes above.
- Modifies the source HTML.
- Auto-emits `.registry.json` without an explicit user request. Manual on every call, same as SVG/PNG export.
