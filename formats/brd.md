# SF format reference: the BRD

This is the first part of the factory format: the exact shape of a Business Requirements Document (BRD). The index generator is written against this page, and so are the instructions for the agents. Every other Planning Document follows the same rules. The BRD’s contents were agreed on 23 and 25 December 2026, and the choices about its exact shape were decided on 30 December 2026. They are listed at the end.

## 1. Rules every Planning Document follows

These apply to the BRD and to every document that follows it.

1. **One file for each document, in the `planning` folder.** The BRD is `planning/brd.md`. Its Decision Record is `planning/brd-decisions.md`.
2. **Front matter.** The file opens with a YAML block between two `---` lines. It says which document this is and which id prefixes it owns.
3. **A narrative.** The first section is written for people. It says in plain prose what the document holds. No script reads it. The Document Review Agent checks it against the entries.
4. **Fixed sections.** The sections are second-level headings with fixed names, in a fixed order.
5. **Entries.** An entry is a third-level heading, then one small fenced `yaml` block, then prose under fixed bold labels.
6. **The YAML block holds only what a script follows or counts.** That means the id, the links to other entries, the risk and the proof line. Everything a person reads to understand the entry is prose.
7. **Every entry has a proof line.** It is a list of one or more proofs. Each proof says who proves the entry, how, and what counts as a pass. A script refuses an entry with no proof.
8. **Ids are never reused and never renumbered.** An entry that is no longer wanted is marked `retired: true` and stays in the file.
9. **Whether something is built is never written here.** A script works it out from merged PR Orders and passing tests.

## 2. The BRD’s front matter

```yaml
---
document: brd
format: 1
prefixes: [BO, CN]
---
```

| Field | Meaning |
| --- | --- |
| `document` | Always `brd` in this file. |
| `format` | The version of the factory format the file follows. It starts at 1. |
| `prefixes` | The id prefixes this document owns: `BO` for business objectives and `CN` for constraints. |

## 3. The BRD’s sections

In this order, with exactly these headings.

| Heading | Holds | Entries |
| --- | --- | --- |
| `## Narrative` | A page for people: what the product is for and how the objectives fit together. | None |
| `## Purpose` | One short paragraph: why the product exists. | None |
| `## Who it is for` | The people the product serves, in plain prose. | None |
| `## Business objectives` | What the business wants the product to achieve. | `BO-n` |
| `## Constraints` | Limits the product must respect whatever it does. | `CN-n` |
| `## Out of scope` | What this product deliberately does not do. | None |

Not in the BRD: features, dates, costs, whether anything is built, and history. Features belong in the PRD. History belongs in the Decision Record.

## 4. A business objective

### The heading

`### BO-1: Capture a thought without losing the thread`

The id, a colon, and a short title.

### The YAML block

```yaml
id: BO-1
risk: normal
proof:
  - who: Business lead
    how: Capture ten thoughts from the terminal during a normal working day.
    pass: All ten are saved, and each took under five seconds.
```

| Field | Required | Allowed values | Meaning |
| --- | --- | --- | --- |
| `id` | Yes | `BO-` and a whole number | The entry’s permanent id. It must match the heading. |
| `risk` | Yes | `high` or `normal` | How much depends on getting this right. High risk asks for deeper testing below. |
| `proof` | Yes | A list of one or more proofs | The entry’s proof line. Most entries have one proof. An entry has several when it needs proofs that differ in who does them, how, or what passing means. |
| `who` in each proof | Yes | A role, or `Script` | Who accepts the entry on this proof. |
| `how` in each proof | Yes | One or two sentences | What that person or script does to find out. |
| `pass` in each proof | Yes | One sentence | What counts as a pass. It must be something that can be observed. |
| `retired` | No | `true` | Present only when the objective is no longer wanted. |

The `proof` list is the objective’s proof line. Together its proofs specify the objective’s acceptance test. These rules apply to the proofs of every entry in every Planning Document.

- An entry is proved only when every proof in its list has passing evidence.
- A proof is named by the entry’s id and its position in the list: BO-1 proof 1, CN-1 proof 2. Proofs are added at the end of the list and are not reordered, so a number keeps its meaning.
- When an entry has more than one proof, a test’s tag names the proof it backs, for example `proves("CN-1", 2)`. With one proof, `proves("BO-1")` is enough.
- One proof may hold several conditions, and may be backed by any number of tests.
- A proof field holds one or two sentences. A longer explanation goes in the prose under the block.

When the objective is ready to be tested is worked out by a script and is never written here.

### The prose

Two labelled paragraphs, in this order.

- **Objective.** One or two sentences in the business’s words.
- **Why it matters.** What is lost if the product does not achieve it.

## 5. A constraint

The same shape, with the prefix `CN`. This example has two proofs, because the constraint needs two different kinds of evidence.

`### CN-1: Notes never leave the user's machine`

```yaml
id: CN-1
risk: high
proof:
  - who: Security lead
    how: Run every command with the network switched off, and inspect what the product writes.
    pass: Every command works, and nothing is written outside the user's own folders.
  - who: Script
    how: Scan the code and its packages for anything that opens a network connection.
    pass: None is found.
```

- **Constraint.** The limit, in one or two sentences.
- **Why it matters.** What goes wrong if it is broken.

## 6. A complete small example

Everything below is made up.

````markdown
---
document: brd
format: 1
prefixes: [BO, CN]
---

# My Memory: Business Requirements Document

## Narrative

My Memory helps one person keep hold of what they notice and think
while they work. This document says what the product must achieve
for that person and the limits it works within. It has two objectives
and one constraint.

## Purpose

Thoughts arrive while people are busy with something else, and most
are lost. My Memory exists so that a thought can be kept in seconds
and found again when it is useful.

## Who it is for

One person working at a computer, comfortable with a terminal, who
wants their notes kept on their own machine.

## Business objectives

### BO-1: Capture a thought without losing the thread

```yaml
id: BO-1
risk: normal
proof:
  - who: Business lead
    how: Capture ten thoughts from the terminal during a normal working day.
    pass: All ten are saved, and each took under five seconds.
```

**Objective.** A person can save a thought in a few seconds without
leaving what they are doing.

**Why it matters.** If saving a thought is slow, people stop doing
it, and the product holds nothing worth finding.

### BO-2: The product can be changed safely and cheaply

```yaml
id: BO-2
risk: normal
proof:
  - who: Engineering lead
    how: Review the last milestone's record of changes and their test results.
    pass: Every change passed every earlier test, and none needed work outside its own PR Order.
```

**Objective.** A new capability can be added without breaking what
already works.

**Why it matters.** The product will grow for years. If each change
risks the rest, growth stops.

## Constraints

### CN-1: Notes never leave the user's machine

```yaml
id: CN-1
risk: high
proof:
  - who: Security lead
    how: Run every command with the network switched off, and inspect what the product writes.
    pass: Every command works, and nothing is written outside the user's own folders.
  - who: Script
    how: Scan the code and its packages for anything that opens a network connection.
    pass: None is found.
```

**Constraint.** Everything the user captures is stored only on their
own computer.

**Why it matters.** The notes are private. One leak would end the
user's trust in the product.

## Out of scope

Sharing notes with other people. Use on a phone.
````

## 7. What the index generator checks in the BRD

An error stops the run. The first version, for pass 1 of the trial, makes these checks.

| Check | Example of a failure |
| --- | --- |
| The front matter is present and has its three fields. | `document` is missing. |
| `format` is a version this index generator knows. | `format: 3` when the generator knows 1 and 2. |
| The six sections are present, in order, with exactly the fixed names. | `## Constraints` comes before `## Business objectives`. |
| Every entry heading is followed by exactly one `yaml` block, and the block parses. | A tab character breaks the YAML. |
| Each id uses a prefix this document owns, in the right section. | A `CN-` entry under Business objectives. |
| Each id is unique. | Two entries are `BO-2`. |
| The id in the heading matches the id in the block. | The heading says `BO-3` and the block says `BO-2`. |
| Every required field is present and not empty. | `risk` is missing. |
| `proof` is a list with at least one proof, and every proof has `who`, `how` and `pass`, none of them empty. | `proof` is an empty list, or the second proof has no `pass`. |
| `risk` is `high` or `normal`. | `risk: medium`. |
| Each entry has its labelled paragraphs. | **Why it matters.** is missing. |

Added before pass 2, when the PRD exists: a warning for an objective that no capability serves.

## 8. What the index holds for each BRD entry

One record for each entry. The index is rebuilt on demand and is never stored in the repository. It is written as JSON, so that every other script can read it with no outside package. The index generator alone reads the YAML blocks, and it alone uses a YAML package (PyYAML).

```json
{
  "id": "BO-1",
  "kind": "objective",
  "document": "brd",
  "file": "planning/brd.md",
  "line": 29,
  "title": "Capture a thought without losing the thread",
  "risk": "normal",
  "retired": false,
  "proof": [
    {
      "number": 1,
      "who": "Business lead",
      "how": "Capture ten thoughts from the terminal during a normal working day.",
      "pass": "All ten are saved, and each took under five seconds."
    }
  ]
}
```

The BRD is the top of the chain, so its entries have no links upward. Links appear in the index when the PRD’s capabilities name the objectives they serve.

## 9. Choices decided on 30 December 2026

All six are decided.

1. **The proof line is in the YAML block, as a list of one or more proofs, each with `who`, `how` and `pass`.** It is in the block because a script must check that it exists, copy it word for word into the Verification Plan and the build packet, and include it in the entry’s hash. It is a list because one statement sometimes needs proofs that differ in who does them, how, or what passing means. The alternative was prose under a label, with a flag in the block.
2. **The id appears in the heading and in the block.** A reader needs it in the heading and a script needs it in the block. A check makes sure the two agree. The alternative was the heading alone.
3. **Every kind of entry has the same proof shape.** A constraint’s proofs have the same three fields as an objective’s. One shape is simpler for the script and for the reader.
4. **A retired entry stays, marked `retired: true`.** That keeps the id from ever being reused.
5. **`format: 1` in the front matter.** It records which version of the factory format the file follows, so a later index generator can say plainly what must change, or convert the file. It is a whole number and rises only when the shape changes in a way a script must know about. The alternative was no version line.
6. **A flat `planning` folder, with each Decision Record named after its document and kept beside it:** `planning/brd.md` and `planning/brd-decisions.md`. The one subfolder is `planning/milestones`, which holds one verification plan file for each milestone. The alternative was a subfolder for Decision Records.
