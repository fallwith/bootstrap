---
name: pr-it
description: "Run the PR it shorthand: commit, push, open the PR, then any post-PR steps the repo's personal instructions define. Use only when the user message contains the literal phrase PR it, case-insensitive, optionally followed by a suffix such as no sandbox."
---

# "PR it"

Strict trigger: the user message contains the literal phrase
"PR it" (case-insensitive). Anything else -- "ship it", "open
the PR", "PR this", "go ahead and PR this" -- is NOT a match;
ask for confirmation before running the workflow.

Always assume the PR does not yet exist. The shorthand creates
a new PR; do not auto-detect an existing PR via `gh pr view`.
If a PR already exists for the branch on origin, prompt the
user before proceeding.

Steps, executed sequentially -- never advertise success before
the previous step lands (no parallel "do it" + "label it"):

1. Stage and commit per the commit message conventions in your
   instructions.
2. Push the branch (`git push -u origin <branch>` if needed).
3. Open the PR per the pull request conventions in your
   instructions: template, ticket link, and target the branch
   you branched from.
4. Run any post-PR steps the repo's personal instructions define
   for "PR it", in their order, each only after the previous one
   has landed. Those instructions also define any suffix that
   skips them (e.g. "PR it no sandbox"). With no such steps
   defined, stop after step 3.
