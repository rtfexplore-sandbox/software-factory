# Input documents

The documents that tell the factory what to build. Each comes in two files: a Current State document (what is true now, which is what a coding agent reads) and a decision record (the history of why, added to and never edited).

| Current State | Decision record | What it covers |
|---|---|---|
| [requirements.md](requirements.md) | [requirements-decisions.md](requirements-decisions.md) | What the product must do, as scenarios with concrete examples |
| [architecture.md](architecture.md) | [architecture-decisions.md](architecture-decisions.md) | How it is built, including the only packages it may use |
| [testing.md](testing.md) | [testing-decisions.md](testing-decisions.md) | How it is tested |

When the two files differ, the Current State document wins.

[glossary.md](glossary.md) defines the product's own terms. A PR that brings in a new term adds it there.
