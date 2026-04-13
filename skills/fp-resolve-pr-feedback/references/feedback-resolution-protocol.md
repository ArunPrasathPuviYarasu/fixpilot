# Feedback Resolution Protocol

## Evaluation Criteria

Before fixing anything, evaluate the reviewer's comment:

| Signal | It's valid | It's wrong |
|--------|-----------|-----------|
| Reviewer points to specific line | Almost always valid | — |
| Reviewer quotes documentation/style guide | Valid — follow the guide | — |
| Reviewer suggests alternative approach | Evaluate: is it genuinely better? | If our approach follows CLAUDE.md and theirs doesn't |
| Reviewer asks "why" | Answer clearly — may indicate unclear code | — |
| Reviewer says "this is wrong" without explanation | Ask for clarification | — |

## Resolution Patterns

### Pattern 1: Missed Call Site
Reviewer: "You fixed line 59 but line 128 has the same issue"
→ Fix line 128. Record `missed_call_sites` in learning engine.

### Pattern 2: Wrong Layer
Reviewer: "This belongs in the service layer, not the adapter"
→ Move the code. Record `wrong_layer` in learning engine.

### Pattern 3: Generated File
Reviewer: "This file is auto-generated, your changes will be overwritten"
→ Revert. Find source. Record `modified_generated_file` in learning engine.

### Pattern 4: Test Quality
Reviewer: "This test doesn't cover the edge case where input is nil"
→ Add the test case. This is valid feedback — better tests.

### Pattern 5: Naming
Reviewer: "Function should be called SanitizeURL not StripAccessToken"
→ Rename if it matches repo conventions. Check existing names in the file.

## Never Argue About

- **Style/convention** — if the reviewer cites a style guide or CLAUDE.md, they're right
- **Naming** — if they suggest a clearer name, take it
- **Test coverage** — if they ask for more tests, add them
- **Missing comments** — if complex logic needs explanation, explain it

## Okay to Pushback On

- **Alternative approach** that doesn't follow CLAUDE.md architecture
- **Unnecessary abstraction** that over-engineers a simple fix
- **Scope creep** — reviewer wants you to fix unrelated things in the same PR
