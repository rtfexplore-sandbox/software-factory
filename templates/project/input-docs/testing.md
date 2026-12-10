# Testing: current state

How the product is tested. Why: [testing-decisions.md](testing-decisions.md).

## Test first

Every piece of behaviour gets a failing test first, then the code that makes it pass.

## Every scenario has a test

Each scenario in [requirements.md](requirements.md) has at least one test whose name includes its id.

## Levels

<!-- The levels of test (such as unit, command and end to end), what each checks and how. -->

## Rules for test data and test runs

- Made-up test data only, never real personal data.

## Commands

- Tests: `scripts/test`
- Lint and format check: `scripts/lint`
