# Portable review method

Apply this method to every Rearview review.
It supplies review coverage; Rearview still owns publication and its gates.

## Fit the repository workflow

Read the repository's review skill and applicable instructions first.
Map its passes to the requirements below.
A pass may satisfy several requirements.
Preserve repository lane names and avoid repeating satisfied work.
Without a repository review skill, use this method as the complete review core.

Resolve conflicts before starting the review.
Do not silently ignore a repository rule, including a rule against combining
workflows or examining unchanged code.
If no authorized interpretation satisfies both, record the conflict and stop
the review until the methodology is reconciled.
An incomplete review is not a clean review.

This method does not import another repository's framework conventions,
severity rules, domain assumptions, or lane registry.
Apply Rearview's Review Authority rules to every candidate.
Personal preferences govern reviewer conduct, not another author's code.

## Derive behavior before trusting assertions

Read the complete diff and identify the behavior it changes.
For important aggregates, state transitions, permissions, and contracts,
derive a small expected result independently of the new tests' assertions.
Use source requirements and actual consumer behavior as evidence.
Record assumptions when the contract cannot be established.

Compare those results with both implementation and tests.
A test that agrees with the implementation can encode the same mistake.
Explain why an expected count, membership, access decision, or transition
follows from the inputs.
Prefer specific expected records or states over unexplained counts.

Choose scenario dimensions from the changed behavior, including these when
relevant:

- Empty, single, and multiple inputs or related records.
- Missing, optional, duplicate, and shared relationships.
- Lifecycle states such as active, deleted, overridden, or expired.
- Boundaries, longer date ranges, recurrence, and time-zone transitions.
- Authorized and unauthorized callers, including omitted trust signals.
- Existing and newly reached callers or consumers.

Record expected outcomes for the relevant combinations.
When two enumerable axes jointly cause the defect, inspect their direct
cross-product rather than stopping at one example.
Do not turn this into a mandatory matrix of unrelated scenarios.
For prose-only changes, check the stated instructions against their consumer.
For example, a successful operation may validly return no rows.

## Follow changed reach and contracts

Trace changed values and control flow to the actual consumer or authorizer.
Read unchanged code when the change newly reaches it or changes its inputs.
Do not reject a candidate solely because its failing line is unchanged.
Establish what the patch introduced, exposed, or materially affected.
Name that relationship in any retained finding.
Unrelated pre-existing defects remain outside this review.

Check both sides of changed API fields, enums, categories, and shared data.
Use mapped local companion sources and pinned dependencies first.
Research another source only when it can settle a concrete contract question.
Record unavailable consumer evidence as a coverage gap.
Do not treat mocks or a producer's assertions as consumer acceptance.

## One independent cold read

Run exactly one independent cold read.
A repository's existing cold pass satisfies this requirement when its briefing
preserves independence.
Use a fresh context with the diff, exact base and head, permitted source access,
required privacy and safety instructions, and output format.
Keep author rationale, previous approvals, earlier findings, expected experiment
answers, and coordinator conclusions out of the brief.
Do not omit safety or instruction authority to achieve independence.

Ask the reader to identify concrete questionable behavior from the patch.
The reader reports candidates with locations and evidence for verification.
It does not edit source, execute project code, or publish.
If no fresh context is available, record the missing independent pass.
Re-reading in the already briefed context does not establish independence.

Use an independent reviewer context for the ordinary cold pass.
Native `codex review` is optional and requires an explicitly requested experiment.
Verify its actual invocation, instruction delivery, output capture, and safety
boundary before experimenting with it.
Do not assume that selecting a review command enforces read-only execution.

## Verify and reconcile

The coordinator reads the complete diff and verifies every retained candidate.
Check the location at the exact head, each factual premise, reachability, and
consequence.
Search for safeguards or consumer behavior that disprove the claim.
Settle cheap source questions before reporting uncertainty.

Record each substantive candidate as retained, disproved, duplicate, or
unverified, with evidence and a reason.
Merge candidates sharing a cause without losing distinct consequences.
A duplicate needs the existing thread or candidate it duplicates.
Separate missing coverage from demonstrated defects.
Keep unresolved uncertainty explicit; do not convert it to a clean result.

Record completed passes, independent expected outcomes, and material coverage
gaps in `review_evidence` when producing a normalized sidecar.
Use the schema supported by the current normalizer.
Include `version: 1`, `instruction_revision`, `model`, `reasoning_effort`,
`cli_version`, `passes`, `expected_outcomes`, `candidates`, and `coverage_gaps`.
Each pass records `name`, `status` (`complete` or `incomplete`), and `artifact`.
Each candidate records `claim`, `disposition`, and `evidence`.
Use a content hash of the actual skill and method text for the instruction
revision; identify additional repository instructions in the pass artifacts.
Use wrapper-provided model and effort, or explicitly record `unknown`.
Obtain the CLI version with `codex --version`; never inspect private
configuration or environment values for provenance.
Empty outcome or candidate lists are valid when no corresponding behavior or
substantive candidate arose.
The record explains what was examined; it does not certify review quality.
Missing required passes make the review incomplete.
An empty findings list alone never establishes complete coverage.
