---
paths:
  - "**/*.rb"
  - "**/*.rake"
  - "**/Gemfile"
---

# Ruby

Loaded when a Ruby file is read or written. Rails console snippets
and test naming stay in `~/CLAUDE.md`, since they apply before any
`.rb` file is touched.

## Idiomatic Ruby & TIMTOWTDI
- Prefer idioms native to the language: postfix conditionals, guard
  clauses, `unless`, blocks as first-class constructs, expressive
  one-liners where they read clearly.
- **TIMTOWTDI.** Where several idiomatic approaches exist, favor the one
  fitting the surrounding code's personality. Consistency comes from
  taste, not from always picking the same hammer -- so when enhancing
  existing code, match what the majority there already does.
- **Use the latest Ruby syntax** the project supports -- check
  `.rubocop.yml` target version, then Gemfile, then `.ruby-version` /
  `.tool-versions`.
- **Hash syntax**: Ruby 1.9 (`key: value`), except string keys, which
  take a hash rocket (`'key' => value`).
- **Strings**: interpolation over concatenation; single quotes unless
  interpolating, then double.
- **Block syntax**: `{}` when the primary purpose is to return a value,
  `do..end` when it is to execute code -- but defer to project RuboCop
  rules.
- **Collection size**: `#size` over `#length` or `#count` for arrays and
  hashes.
- **`allow_nil` over `nil` in inclusion validations**:
  `validates :field, inclusion: { in: [true, false] }, allow_nil: true`.
- **Extract at two occurrences, not three.** Applies to shared methods,
  `let` blocks, `before_action` callbacks, query scopes.

## Method Organization
- Standard Rails classes follow Rails conventions. Other classes: group
  by visibility, alphabetize within each group.

## Security
- **`sanitize_sql_like` does not prevent SQL injection** -- it escapes
  LIKE wildcards (`%`, `_`), not quotes. Use `?` bind placeholders for
  user input.
- **Trust signals in a request payload are untrusted.** Gate on the absent
  case: requiring a field to equal an expected value lets a caller opt out
  by omitting it.
- **Never expose raw exceptions to API clients.** Log server-side,
  return a generic message.

## Database
- **Wrap multiple operations in `ActiveRecord::Base.transaction
  do..end`** -- everything that should succeed or fail together.
- **Push work to the database.** Prefer `DISTINCT ON`, `COUNT`,
  aggregate `WHERE` over loading records into Ruby to filter or dedup.
- **Prevent N+1 queries.** Any iteration touching associations must
  `includes`/`preload`. A hard gate, added proactively rather than after
  review feedback.
- **`#size` over `#count` on relations.** `count` always issues a SQL
  COUNT; `size` reuses already-loaded records or a counter cache;
  `length` loads the whole relation into memory. The exception is a
  loaded-but-stale relation, where `count` is what you want.
- **Park repeated computation in constants** -- a `.to_a` or `.freeze`
  on a static value during every invocation belongs in a constant.
- **`where(col: [])` skips the query when loading rows, but not when
  aggregating.** `WhereClause#contradiction?` short-circuits the record
  readers -- `to_a`, `pluck`, `exists?`, `first` all return empty having
  issued nothing. `count`, `size` and `maximum` do not: they send real
  SQL ending in `AND 1=0`. The relation is NOT a `NullRelation` (`none`
  is), and `to_sql` still shows the `1=0`, so neither is evidence either
  way -- measure with a `sql.active_record` subscriber.
  - So a `return X if list.empty?` guard in front of a `pluck` saves
    nothing, and a spec pinning its query count asserts something that
    cannot fail. In front of a `count` the guard is real.
  - Verified on Rails 7.0.10. Check before relying on it: review agents
    assert the opposite confidently, and the `#size` over `#count` rule
    above does not rescue you here -- `size` on an unloaded relation
    issues the same COUNT.

## Testing Approach - Test-Driven Development (TDD)
- **The test diff alone should tell the complete story of the change.**
  Tests are the desired behavior -- get alignment there first.
- **Always write failing tests first.** For bugfixes they must
  explicitly fail against the unmodified code.
- Real object instantiation over mocking where possible. Follow the test
  patterns and conventions already in the codebase.
- Only the minimum code to pass, then refactor while keeping the tests
  green.
- **100% isolated coverage**: each `.rb` file hits 100% running only its
  own spec file.
- **Full branch coverage on changed code**: Codecov tracks each branch
  independently, so exercise both sides of every `if`/`unless`/ternary
  the change touches.

## Test Style
- **Minitest assertions in RSpec**: `assert`/`refute` over
  `expect().to be true/false`.
- **`be` over `eq`** for direct value comparisons.
- **Test both sides of filters.** Create data that should be excluded
  and verify it is -- matching-only data proves nothing about filtering.
- **Assert on specific records, not counts.** `include(expected_record)`
  over `results.size`; counts break under parallel test runs.
- **Assert rendered output exactly.** User-visible text, dates and amounts
  get an `eq` against the expected value. `start_with`, `include`, `match`
  and `not_to be_nil` pass straight through a format regression.
- **Be cautious with `let_it_be`** -- records survive across examples but
  `DatabaseCleaner` truncation can delete them between examples. Use
  `let!` when the cleaning strategy needs per-example setup.

