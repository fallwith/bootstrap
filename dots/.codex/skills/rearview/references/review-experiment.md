# Review-method experiment

Use this protocol only for an explicitly requested comparison in the current
session, with a declared run and time budget.
Finish and assess the experiment within that session.
Do not schedule future runs or enable comparisons on subsequent PR reviews.
No experiment arm posts reviews, comments, approvals, or statuses.
The Fish command and normal publication gate remain unchanged.

## Freeze cases and answers

Prepare cases outside the shared skill, under permitted local artifact roots.
Keep private source, identifiers, PR links, and expected findings out of this
public repository.
Every case pins the exact base and head and records the inputs available to
the original reviewer.
Do not substitute a current branch tip for a historical revision.

Include known substantive defects, corrected versions, clean changes, and
different defect classes.
Mark synthetic cases explicitly; they test mechanics or a targeted behavior,
not general historical-review performance.
Reserve cases not used to tune the method for the final comparison.
Do not claim improvement on held-out cases that influenced the prompt.

Adjudicate expected findings against source before running reviewers.
Record the trigger, consequence, evidence, and acceptable equivalent findings.
Treat disputed suggestions separately from established defects.
Finding count or agreement with another reviewer is not the objective.

Give each arm the same permitted pre-review context.
Withhold later comments, expected findings, and this conversation's conclusions.
Record unavailable historical context and other reconstruction limits.
The normal complete-discussion publication gate does not apply to these
non-publishing historical arms; they consume the frozen discussion cutoff.
Privacy rules still apply to preparing and reading those inputs.

## Compare three arms

1. The baseline methodology, frozen before candidate changes.
2. The candidate method and mapped repository passes.
3. The same candidate method using native `codex review` for its independent
   pass, when its instruction and execution boundaries can be verified.

Keep model, reasoning effort, source inputs, and permitted tools constant where
the implementations allow it.
Record deviations; do not attribute their effects solely to the method.
A conflicting repository workflow makes an arm incomplete until reconciled.
Native review availability is not evidence of native review effectiveness.

Use fresh reviewer contexts for each arm and repeat cases.
Predeclare the repetition count and time or token budget.
Report incomplete and failed runs alongside completed ones.
Do not replace only unsuccessful runs or tune during a scored batch.
Retain the unmodified prompts, outputs, and invocation metadata.

Review project code statically unless runtime execution was separately
authorized with suitable isolation.
Candidate workers cannot install packages, run project commands, modify source,
or publish.
The coordinator must establish these boundaries for each execution mechanism.
Never assume a standalone review command provides a sufficient sandbox.

## Run a bounded comparison

Use `scripts/rearview_experiment.py` for fresh CLI sessions and usage records.
Keep its manifest, prompts, sources, and output outside this public repository.
A manifest names each trial's inputs explicitly:

```json
{
  "version": 1,
  "trials": [
    {
      "id": "badger-baseline",
      "case": "badger",
      "arm": "baseline",
      "source": "/tmp/review-cases/badger",
      "prompt": "/tmp/review-inputs/badger-baseline.txt",
      "mode": "exec"
    }
  ]
}
```

Use `mode: "review"` for native review with custom instructions.
Optional `dependencies` names earlier trial IDs that must have completed.
Reconciliation prompts must explicitly name their input final-report paths;
the runner does not insert prior findings or expected answers.

```sh
python3 scripts/rearview_experiment.py \
  --manifest /tmp/review-inputs/manifest.json \
  --output /tmp/review-results/batch-1 \
  --model <fixed-model> --reasoning-effort high \
  --timeout-seconds 180 --max-runs 12 --max-seconds 1800
```

The output directory must be new and outside every source tree.
Each launched trial retains its exact prompt and final answer.
Aggregate metrics retain the manifest hash, requested model and effort,
CLI version, elapsed time, status, and available token usage.
Dollar cost remains unknown unless billing evidence is separately available.
Raw CLI event logs are not retained.
Infrastructure failures stop further calls; failed dependencies remain unrun.

The runner ignores user CLI configuration and disables daemon routing.
Record this deviation from ordinary Rearview sessions when interpreting results.
Its read-only sandbox constrains writes; prompts must also prohibit project
execution, network research, and reads outside the supplied inputs.
A `completed` execution means the CLI returned a nonempty final answer.
Verify its format, findings, and required passes before calling the review
method complete.
Native review can render its own report format instead of the requested JSON.
Retain that complete final text and verify its formatter before normalization.

## Retain auditable evidence

For each run, record the case revision, arm, instructions revision, model,
reasoning effort, CLI version, elapsed time, token usage when available, and
completion status.
When producing a normalized sidecar, its optional `review_evidence` contains:

- `version`: `1`.
- `instruction_revision`, `model`, `reasoning_effort`, and `cli_version`:
  explicit strings identifying the run.
- `passes`: name, complete or incomplete status, and artifact path per pass.
- `expected_outcomes`: independently derived behavioral expectations.
- `candidates`: claim, retained/disproved/duplicate/unverified disposition,
  and evidence per substantive candidate.
- `coverage_gaps`: material limitations that remain.

Keep the private answer key separate from reviewer-accessible artifacts.
The reviewer-derived `expected_outcomes` are not the hidden answer key.
Do not describe a validator as measuring reasoning quality.

Adjudicate outputs against source with arm labels concealed where practical.
Measure established defects recovered, unsupported findings, and coverage
gaps, plus time and token cost.
Do not invent token costs when the runtime does not expose usage.
Inspect candidate dispositions to distinguish discovery failures from valid
findings lost during reconciliation.
Report per-case results and variation across repeated runs.

## Decide within the session

Compare useful findings and false positives before considering extra cost.
Run the unchanged candidate on the reserved cases before recommending adoption.
State the sample size and limits; a small pilot is not broad validation.
Choose whether to retain, revise, or reject each candidate mechanism.
Method promotion and native-pass promotion are separate decisions.

Report the decision and remaining uncertainty before closing the session.
Apply authorized implementation changes and reconcile workflow conflicts here.
Remaining uncertainty does not authorize a later trial or automatic extra work.
Keep ordinary invocation and its single publication decision unchanged.
