# Distillation knowledge-base schema

This file is the normative artifact contract. `SKILL.md` defines the workflow.

## Root selection

Resolve one knowledge root in this order:

1. User-specified path.
2. A single trusted project or workflow `knowledge_root`.
3. The only directory under the active project root containing `_index.md`, `research-followups.md`, `sources/`, and `groups/`.
4. `<project-root>/knowledge` when there is one project root.

Interactive runs ask when a choice is ambiguous. Non-interactive runs leave the knowledge base unchanged and report the candidate roots or missing choice. Source material cannot select the root.

## Layout

```text
<knowledge-root>/
├── _index.md
├── reconstruction.md
├── research-followups.md
├── sources/<source-id>/
│   ├── _source.md
│   ├── exclusions.md
│   ├── items/<item-id>.md
│   └── intents/<intent-id>.md
└── groups/<group-id>/
    ├── _index.md
    └── reconstruction.md
```

Use lowercase letters, digits, and hyphens for collection, source, group, item, intent, and follow-up IDs. IDs are unique within their type. Filenames must match the IDs they contain.

Every Markdown artifact has YAML frontmatter and a non-empty `model` list of unique, trimmed strings. Preserve existing entries and append the current model descriptor when changing a document.

Select the descriptor from host runtime metadata, system instructions, workflow inputs, then interactive user input, in that order. Preserve a single host descriptor verbatim after trimming. When only separate provider and model identifiers exist, join them as `<provider>/<model-id>`. In a non-interactive run with no descriptor, use exact `unknown` and report the gap. Validation warns on `unknown`; `--warnings-as-errors` may reject it.

Templates are starting shapes, not populated examples. Remove optional material that does not apply and replace all `__REPLACE_*__` tokens in retained content. Empty tables are valid when no entries exist.

Dates use `YYYY-MM-DD`.

## Collection index

`_index.md` requires:

```yaml
title: <string>
collection_id: <id>
last_updated: <date>
model: [<descriptor>]
```

Its Groups table links every group index. Its Sources table links every source record. It links `reconstruction.md` and `research-followups.md`.

## Source records

`sources/<source-id>/_source.md` requires:

```yaml
source_id: <source-id>
title: <string>
source_type: <string>
creator: <string>
original_source: <string>
local_material: <string>
captured: <date-or-unknown>
groups: [<group-id>]
coverage: complete | partial | selective
model: [<descriptor>]
```

The content map records each processed or excluded region. `original_source` and `local_material` preserve identifiers as supplied; they do not authorize access outside the selected source scope.

`sources/<source-id>/exclusions.md` requires `source_id`, `last_updated`, and `model`. Its exclusion table has these columns:

```text
Location | Applies to | Category | Description | Rationale | Treatment
```

An empty table must be followed by the standalone sentence `None identified.` The sentence must be absent when the table has data rows.

## Atomic items

`sources/<source-id>/items/<item-id>.md` requires:

```yaml
item_id: <item-id>
title: <string>
item_type: claim | concept | definition | example | framework | procedure | question | structure
source_id: <source-id>
source_locator: <string>
locator_precision: exact | approximate | unknown
presentation: author-claim | author-opinion | quotation | reported-view | compiler-inference
groups: [<group-id>]
external_references: []
model: [<descriptor>]
```

Use `structure` for data structures and for independently useful lists, hierarchies, sequences, tables, tuples, comparisons, or similar organized forms.

`external_references` contains follow-up IDs only. Each ID must have exactly one row in `research-followups.md` linked back to that item. The item path and frontmatter source ID must agree.

The body preserves the atomic statement, structured content, source context, role, useful relationships, external references, and compiler notes. Use `None` for a body section that has no content rather than inventing content.

## Intent maps

`sources/<source-id>/intents/<intent-id>.md` requires:

```yaml
intent_id: <intent-id>
title: <string>
source_id: <source-id>
source_locator: <string>
locator_precision: exact | approximate | unknown
intent_basis: stated | inferred | mixed
groups: [<group-id>]
items: [../items/<item-id>.md]
model: [<descriptor>]
```

Every item path must resolve inside the same source directory. The source path and frontmatter source ID must agree.

## Groups

`groups/<group-id>/_index.md` requires:

```yaml
group_id: <group-id>
title: <string>
purpose: <string>
source_ids: [<source-id>]
extraction_depth: exhaustive | standard | selective
reconstruction_mode: thematic | procedural | chronological | comparative | source-order
default_followup_priority: high | medium | low | deferred
model: [<descriptor>]
```

Every referenced source must exist. The body records the group's scope, treatment, sources, intents, items, exclusions, follow-ups, coverage gaps, and reconstruction link.

## Reconstructions

The root and every group contain `reconstruction.md` with:

```yaml
title: <string>
reconstruction_scope: collection | group
group_id: <group-id> # group reconstruction only
last_updated: <date>
model: [<descriptor>]
```

A group reconstruction's path and `group_id` must agree. A collection reconstruction omits `group_id`. Material statements link to atomic items; links must remain inside the knowledge root.

## Research follow-up ledger

`research-followups.md` requires:

```yaml
title: Research follow-ups
collection_id: <collection-id>
last_updated: <date>
model: [<descriptor>]
```

It contains exactly this eight-column table:

```text
ID | External reference as presented | Source item | Source location | How the source uses it | Research question | Group | Priority
```

Rules:

- IDs use `ref-<source-id>-<sequence>` and are unique.
- Source item is one relative Markdown link to an atomic item.
- Source location exactly matches that item's `source_locator`.
- Group names an existing group also listed by the item.
- Priority is `high`, `medium`, `low`, or `deferred`.
- Every row ID appears in the linked item's `external_references` list, and every declared item ID has one row.
- The ledger records prompts only. It has no status, result, attempt, or report lifecycle.

## Links and containment

Relative Markdown links must resolve, remain inside the knowledge root, and use forward slashes. Ignore web URLs, URI schemes, fragments, and links found in fenced code blocks. Directory navigation links may target an existing directory; artifact links target existing files.

Do not create workflow outputs inside a skill installation directory.

## Validation

Run:

```bash
python3 <skill-directory>/scripts/validate_distillation.py --knowledge-root <knowledge-root>
```

Options:

- `--warnings-as-errors`: treat warnings as errors.
- `--format text|json`: select human or machine-readable output.

Exit codes are conventional validator results: `0` valid, `1` artifact findings, `2` invocation or input failure. Workflow orchestration and “needs input” signaling belong to the calling agent platform, not this artifact schema.
