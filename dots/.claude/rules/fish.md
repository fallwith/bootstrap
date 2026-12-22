---
paths:
  - "**/*.fish"
---

# Fish Shell

- `set -l` inside `if`/`else`/`for` does NOT persist to the enclosing
  function scope. Declare before the conditional and assign inside, or
  use a command-prefix (`set -l cmd git --flag=value`, then `$cmd args`).
- Linting: `fish -n <file>` syntax, `fish_indent --check <file>` format.
