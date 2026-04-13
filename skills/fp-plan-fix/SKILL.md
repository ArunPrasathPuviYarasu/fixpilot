---
name: fp:plan-fix
description: "Plan the fix approach before writing code. Evaluates which repo, which layer, all call sites, generated files, and alternative approaches. Outputs a fix plan that code-implementer follows. Use between RCA and implementation."
argument-hint: "<issue-key>"
allowed-tools: Bash, Read, Glob, Grep
user_invocable: true
---

# Plan Fix

Structured approach planning before touching code. Like `ce:plan` but for bug fixes.

## References

- `references/approach-evaluation.md` — decision framework for choosing the right approach
- `agents/fix/references/architect-checklist.md` — 7-point checklist

## Protocol

### Phase 1: Load Context

Read RCA from `.claude/fixpilot/issues/<KEY>/rca.md`. If not present, run `/fp:reproduce-bug` first.

### Phase 2: Find All Affected Code

```bash
git grep -n "<pattern>" -- ':(exclude)vendor/'
```

Record: file count, package count, generated file count.

### Phase 3: Evaluate Approaches

For each possible approach, score against the 7-point architect checklist.

Present comparison:

```
Approach A: Fix in utility function (internal/util/)
  ✓ Right repo  ✓ Right layer  ✓ No generated files
  ✓ Source fix  ✓ Simplest  ✓ Survives regen  ✓ All 5 call sites
  Score: 7/7

Approach B: Fix inline at each call site
  ✓ Right repo  ✗ Wrong layer (duplication)  ✓ No generated files
  ✓ Source fix  ✗ Not simplest  ✓ Survives regen  ✓ All 5 call sites
  Score: 5/7

Approach C: Fix in AI prompt
  ✓ Right repo (prompt)  ✓ Right layer  ✓ No generated files
  ✓ Source fix  ✓ Simplest  ✓ Survives regen  ✓ All call sites
  Score: 7/7 — AND zero code deploy
```

### Phase 4: Select Best Approach

Choose the approach with highest score. If tied, prefer:
1. Zero code deploy (prompt/config change) over code change
2. Single utility over multiple inline fixes
3. Source repo over consumer repo

### Phase 5: Output Fix Plan

Write to `.claude/fixpilot/issues/<KEY>/fix-plan.md`:

```markdown
## Fix Plan: <KEY>

**Chosen approach:** <A/B/C>
**Repo:** <repo name>
**Files to change:** <list>
**Tests to write:** <test scenarios>
**Architect score:** 7/7

### Steps
1. Create branch
2. Write failing test for <scenario>
3. Create utility function in <path>
4. Apply to all <N> call sites
5. Run self-review checklist
6. Run local-verifier
7. Create PR
```
