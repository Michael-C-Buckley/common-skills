# Source Evaluation

Use this reference when a conclusion depends on disputed, indirect, incomplete, or uneven-quality evidence.

## Claim-evidence ledger

Track material claims during research with a compact table:

| Claim | Evidence | Source location | Evidence type | Confidence | Caveat or conflict |
| --- | --- | --- | --- | --- | --- |
| <claim> | <observation, assertion, inference, or unresolved gap> | <URL, file, section, line, page, or record> | <direct-observation, source-assertion, inference, unresolved> | <high, medium, low> | <limit or disagreement> |

Use the ledger as working material. Include it in the final output only when it helps review or audit the conclusion.

Use the evidence types consistently:

- `direct-observation`: The researcher independently observed, measured, executed, or reproduced the underlying behavior, output, or condition.
- `source-assertion`: A source states the claim, but the research did not independently observe it. Merely reading or inspecting that statement remains a source assertion.
- `inference`: The claim follows from identified evidence and reasoning rather than appearing directly in a source.
- `unresolved`: The available evidence does not support a defensible claim.

Evidence type is independent of confidence and source type. Distilled-source `presentation` labels describe how source material presents a statement; they are not research evidence types.

## Evidence hierarchy

Choose the source closest to the claim.

| Claim | Prefer | Use with care |
| --- | --- | --- |
| What code does | Executed behavior, tests, and current source | README summaries and old design documents |
| What a standard requires | Normative standard text and official errata | Tutorials and vendor interpretations |
| What a product supports | Current official documentation and release notes | Forum answers and unsourced comparison pages |
| What happened in an incident | Primary logs, traces, metrics, and timeline records | Recollections written after the event |
| What research found | Original paper, methods, data, and corrections | Abstract-only summaries and press coverage |
| What a person or organization said | Direct statement or authoritative record | Quoted fragments in secondary reporting |

An authoritative source can still be wrong, stale, or outside scope. Evaluate the evidence, not only the publisher.

## Confidence calibration

Use confidence as a summary of the evidence, not as a substitute for explaining it.

- High: Direct, current, reproducible evidence supports the claim, with no material unresolved conflict.
- Medium: Credible evidence supports the claim, but some detail is indirect, conditional, or not independently verified.
- Low: Evidence is sparse, stale, disputed, or primarily inferential.

State a condition or caveat when it affects how a reader should use the conclusion.

## Conflict analysis

Check these causes before treating two sources as contradictory:

1. Different product, branch, version, or deployment
2. Different definition or measurement method
3. Different time period
4. Normative requirement versus observed implementation
5. General behavior versus a documented exception
6. Shared dependence on one incorrect upstream source

If the conflict remains, present both positions, identify the stronger evidence, and explain why the uncertainty matters.
