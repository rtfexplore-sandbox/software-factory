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
