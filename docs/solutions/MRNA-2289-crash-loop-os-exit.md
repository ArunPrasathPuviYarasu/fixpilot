---
issue_key: MRNA-2289
problem_type: error_handling
category: os_exit_on_nonfatal
repo: platform-integrations
confidence: 0.95
resolution: source_fix
files_changed: 1
rework_count: 0
rework_reasons: []
---

# MRNA-2289: Crash loop from os.Exit on event subscription failure

## Problem
When any event broker subscription fails during startup (missing topic, permission issue, Event Broker unavailability), `server/main.go` calls `os.Exit()`, crashing the entire service. Kubernetes restarts → CrashLoopBackOff. All other integrations go down because of one subscription failure.

## Root Cause
`server/main.go` lines 1108-1196 had 11 `os.Exit()` calls for event subscription failures. These are non-fatal optional features — not core dependencies like IAM or VStore.

## Fix
Replaced all 11 subscription `os.Exit()` calls with `logging.Errorf()`. Core dependency exits (IAM, VStore, Elastic, Redis) kept as-is — those are genuinely fatal.

## Lessons Learned
1. **Spot-check Done bugs** — this bug was marked "Done" because the trigger (missing topic) was fixed. But the root cause (os.Exit on non-fatal) was never fixed. The 4-scan protocol caught it.
2. **Fix ALL occurrences** — `git grep os.Exit` found 93 total. 11 were in subscription blocks. Fixed all 11, not just the LinkedIn one from the bug report.
3. **Core vs optional** — startup dependencies (IAM, VStore) are fatal. Event subscriptions are optional. Different error handling for different criticality.
