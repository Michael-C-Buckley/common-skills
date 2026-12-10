---
name: write-clear-technical-prose
description: Write or revise precise, concise, neutral technical prose while preserving meaning. Use when wording is the primary task in documentation, README text, design notes, reports, procedures, PR descriptions or review comments, release notes, warnings, or error messages, or when another workflow requests a prose-polishing pass. Do not use for code-correctness review or merely because a technical answer should be clear.
---

# Write Clear Technical Prose

Write for readers who need to understand or act without guessing. Preserve technical meaning before improving style.

Use these constraints as a practical writing standard. Do not claim formal ASD-STE100 compliance.

## Protect literal content

Do not rewrite these items unless the user explicitly asks:

- Code and identifiers
- Commands, paths, URLs, and configuration syntax
- Quoted source text
- Logs, protocol fields, and machine output
- Required product, legal, and domain terms

When another workflow owns a structured artifact, its artifact contract takes precedence. Protect machine-readable and workflow-controlled structure unless the user requests a schema change or the owning workflow requires a narrow mechanical metadata update:

- YAML frontmatter and metadata keys
- IDs, sentinels, enums, status values, and priority values
- Required headings, table columns, and table order
- Link targets and source-attribution labels

Edit only narrative prose in a knowledge base, research memory, or other validated artifact. Then apply only the owning workflow's required mechanical updates. For example, a distillation prose edit preserves other frontmatter but appends the current model descriptor. Run the artifact owner's validator afterward.

## Preserve meaning

- Keep facts, requirements, limits, warnings, uncertainty, and exceptions.
- Keep necessary conditions next to the actions that depend on them.
- Keep evidence next to the claim it supports.
- Do not invent facts or strengthen unsupported claims.
- Do not replace a precise technical term with an inaccurate common word.
- Preserve normative force. Do not change `must`, `should`, or `may` without justification.

## Choose direct words

- Use one name for one item.
- Use a common word when it preserves the meaning.
- Use `start` instead of `commence` or `initiate`.
- Use `use` instead of `utilize` or `leverage`.
- Use `help` instead of `facilitate`.
- Use `verify` for a check. Use `ensure` only when an action guarantees the result.
- Use `before` and `after` instead of `prior to` and `subsequent to`.
- Use `show` instead of `demonstrate` when reporting evidence.
- Use a direct verb instead of a noun phrase.
- Use American spelling unless the user or project specifies another convention.

Avoid:

- Marketing terms such as `seamless`, `robust`, `powerful`, and `cutting-edge`
- Filler such as `it is important to note` and `as mentioned above`
- Vague pronouns when the noun is not clear
- Idioms that make instructions harder to translate or scan
- Unnecessary synonyms for an established term
- Formulaic headings or conclusions that do not add information

## Use direct sentences

- Use active voice when the actor is known and relevant.
- Name the actor when it helps the reader.
- Prefer a simple verb and a simple tense.
- Put one instruction in each sentence.
- Keep an instruction near 20 words or fewer.
- Keep a descriptive sentence near 25 words or fewer.
- Treat the limits as targets when a split would reduce accuracy.
- Put a condition before the action that depends on it.
- Use articles such as `a`, `an`, `the`, and `this`.
- Avoid contractions in formal technical prose.
- Avoid semicolons and em dashes when a period or comma is clearer.

Apply sentence limits most strictly to procedures, warnings, and error messages.

## Structure for scanning

- Keep one topic in each paragraph.
- Keep a paragraph at six sentences or fewer.
- Use numbered steps for an ordered procedure.
- Put one action in each numbered step.
- Use bullets for unordered facts or choices.
- Use descriptive headings that name the section topic.
- Put prerequisites before the steps that require them.
- Lead with the result or decision when readers need it first.

## Write useful failures and warnings

State the problem, its impact, and the next useful action. Include the expected and actual values when they help diagnosis.

Prefer:

```text
Configuration upload failed: expected HTTP 201, but the server returned HTTP 409. Refresh the resource version and retry.
```

Avoid:

```text
An unexpected error occurred.
```

Do not claim a likely cause unless evidence supports it.

## Choose the output mode

Use the mode implied by the request:

- `rewrite`: Return revised prose. When the user asks only for rewritten text, return only the revision.
- `review`: Identify prioritized wording problems, explain their effect, and suggest focused revisions. Do not silently replace the whole document.
- `polish`: When another workflow delegates a prose pass, edit only the narrative scope that workflow names and return control to it for structural validation.

Ask which mode to use only when the requested deliverable is genuinely ambiguous.

## Rewrite

1. Identify protected literal content and required terms.
2. Mark the facts, requirements, conditions, evidence, and uncertainty.
3. Choose one name for each item.
4. Rewrite with direct verbs and clear actors.
5. Split long sentences and mixed instructions.
6. Remove filler, hype, and repeated conclusions.
7. Compare the revision with the source for meaning loss.

In review mode, quote only the minimum excerpt needed to identify an issue. Separate wording findings from correctness questions and route correctness questions back to the owning workflow.

## Final review

Check that:

1. Each sentence states one clear idea or instruction.
2. Each item has one consistent name.
3. Each action uses a direct verb.
4. Conditions appear before dependent actions.
5. Evidence remains next to its claim.
6. Requirements and uncertainty retain their original force.
7. Code, commands, identifiers, quotations, and output remain unchanged.
8. Frontmatter, IDs, enums, headings, table schemas, link targets, and attribution labels remain unchanged except for a requested schema change or an owning workflow's required mechanical update.
9. Every remaining word helps the reader understand or act.
