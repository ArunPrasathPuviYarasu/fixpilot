# Architect's 7-Point Checklist

Evaluate internally before writing code. If any answer is wrong, redesign silently.

| # | Question | If wrong → |
|---|----------|-----------|
| 1 | **Which repo is the SOURCE?** Prompt bug → prompt repo. Generated code → generator. Proto → vendastaapis. | Switch repos |
| 2 | **Which layer per CLAUDE.md?** Security = utility. Logic = service. Mapping = adapter. | Move code |
| 3 | **Generated file?** `head -5` → DO NOT EDIT? | Find source template |
| 4 | **Source fix or patch?** Fix at earliest common point, not downstream. | Redesign |
| 5 | **Simpler correct approach?** Config/prompt over code. Simpler ≠ shorter hack. | Simplify |
| 6 | **Survives regen/deploy/extension?** No manual steps after regeneration. | Redesign |
| 7 | **All occurrences from git grep?** Every one, not just the one in the bug report. | Fix remaining |

These answers populate the PR's "Architect's Self-Review" table.
