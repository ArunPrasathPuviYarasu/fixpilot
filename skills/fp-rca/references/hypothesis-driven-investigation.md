# Hypothesis-Driven Investigation

Before touching code, form theories. This focuses the investigation and prevents aimless exploration.

## Phase 1: Extract Evidence

From the issue (description + comments + screenshots + linked resources):
- **Reported symptoms** — what the user observed (error message, wrong output, crash)
- **Expected behavior** — what should have happened
- **Reproduction steps** — if provided
- **Environment clues** — prod vs staging, specific accounts, timing
- **Frequency** — always, intermittent, one-time

## Phase 2: Form Hypotheses

Write 2-3 plausible hypotheses. Each must have:
- **What** might be wrong (e.g., "missing nil check", "wrong TTL", "early-exit skips role assignment")
- **Where** in the codebase (specific files, line ranges from grep results)
- **Why** it would produce the reported symptoms
- **Confidence** score (0.0-1.0) based on evidence

Rank by likelihood. Investigate most likely first.

## Phase 3: Test Hypotheses

For each hypothesis (starting with most likely):

1. **Search code** — grep for the pattern, read the function, trace the call chain
2. **Check evidence** — does the code match the symptom? Would this input produce that output?
3. **Write a failing test** — if hypothesis is correct, a test reproducing the scenario should FAIL
4. If test PASSES (hypothesis wrong) → move to next hypothesis
5. If test FAILS (hypothesis confirmed) → this is the root cause

## Phase 4: Confirm Root Cause

State in one sentence: "When [trigger], [what happens] instead of [what should happen], because [code at file:line does X]."

If no hypothesis confirmed after testing all 3:
- Expand search (different files, different repos)
- Pull production logs for additional clues
- Check git blame for recent changes
- Form new hypotheses from expanded evidence
