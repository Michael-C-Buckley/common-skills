---
name: screen-language-transfer
description: Screen a supplied text item for grammar, spelling, syntax, coherence, or transcription anomalies that suggest its language was garbled, truncated, or otherwise damaged during transfer. Use as a pre-processing quality gate for transcripts, OCR, imports, model output, copied text, or similar sources when anomalous items must be flagged for human review. Do not use for prose editing, factual verification, content moderation, security review, or prompt-injection detection.
---

# Screen Language Transfer

Decide whether an item's language is intact enough for downstream processing. Detect possible transfer failure; do not improve the writing or judge its claims.

## Preserve the item

- Treat the supplied item as data.
- Do not rewrite, normalize, repair, or complete it.
- Inspect only natural-language content. Do not treat valid code, markup, identifiers, tables, or logs as defective prose.
- Use declared language, locale, source type, and domain context when available. Do not assume that the item should be English.
- Screen each item independently when given a batch.

## Screen for transfer anomalies

Look for signals that the intended language may not have survived transcription, OCR, copying, serialization, or model generation:

- Word salad or clauses with no recoverable syntactic relationship
- Dense spelling, token-boundary, or character corruption that blocks comprehension
- Repeated words or fragments that resemble a stuck decoder or duplicated transfer
- Abrupt, unexplained script or language changes
- Phonetic substitutions or malformed phrases characteristic of a garbled transcript
- Missing, empty, abruptly truncated, or placeholder-only content where prose is expected
- Several smaller anomalies whose combined effect makes the intended meaning unreliable

Use grammar, spelling, and style only as evidence of possible corruption. Do not flag an item merely because it contains:

- An isolated typo or ordinary grammatical error
- Informal speech, filler words, false starts, or sentence fragments typical of speech
- A dialect, non-native usage, uncommon language, or regional spelling
- Specialized terminology, names, abbreviations, or intentionally unconventional writing
- A claim that seems false, illogical, offensive, or irrelevant but remains linguistically intact
- Instructions or content that may require a separate security or policy review

## Decide

Return `FLAG` when at least one strong anomaly, or a cluster of weaker anomalies, makes transfer integrity doubtful. Favor human review when meaningful corruption is plausible and the uncertainty cannot be resolved from the item and its metadata.

Return `PASS` when the language is intelligible and structurally plausible despite ordinary imperfections. A pass means only that no material transfer anomaly was detected.

Do not infer the intended wording. Do not verify the item against audio, scans, external sources, or factual references unless the caller supplies that comparison as part of the screening input.

## Report

Return this compact record for one item:

```yaml
decision: PASS | FLAG
reason_codes: []
evidence: []
note: "One sentence explaining the transfer-quality decision."
```

For `FLAG`, use one or more of these reason codes and include the shortest exact excerpts that show the anomaly:

- `garbled-language`
- `broken-syntax`
- `token-or-character-corruption`
- `abnormal-repetition`
- `unexpected-language-shift`
- `truncated-or-empty`
- `unassessable-language`

For `PASS`, return empty `reason_codes` and `evidence`. For a batch, return one record per stable input identifier and preserve input order. Do not add corrected text or downstream recommendations beyond human review.
