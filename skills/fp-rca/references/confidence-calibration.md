# Confidence Calibration

All findings must include a numeric confidence score and level.

## Levels

| Level | Threshold | When to assign |
|-------|-----------|----------------|
| **HIGH** | 0.80+ | Full execution path traced: "this input enters here, takes this branch, reaches this line, produces this wrong result." Stack trace + code path confirmed. |
| **MODERATE** | 0.60-0.79 | Bug depends on conditions you can see but can't fully confirm — e.g., value could be null based on caller, but caller isn't in the current code. Or: description + code search narrows to 1-3 files but no stack trace. |
| **LOW** | <0.60 | Bug requires runtime conditions you have no evidence for — timing, specific input shapes, external state. Still attempt the fix, but note the uncertainty. |

## Confidence Boosters

Each of these increases confidence by ~0.10:
- Stack trace with file:line → +0.15
- GCP log entries with matching error → +0.10
- Screenshot showing exact error → +0.10
- Linked PR that introduced the bug → +0.10
- Failing test that reproduces the bug → +0.15
- Confluence doc explaining the component → +0.05
- Comments with triage analysis → +0.05

## Confidence Reducers

Each of these decreases confidence by ~0.10:
- No error message in description → -0.15
- "Sometimes happens" / intermittent → -0.10
- Multiple possible root causes → -0.10
- No reproduction steps → -0.10
- Affected code recently changed by multiple authors → -0.05

## Example

Bug: "access_token leaked in profileImageUrl"
- Stack trace: no → -0.15
- Clear error description: yes → starts at 0.70
- Code search found exact line: yes → +0.15
- git grep found all 5 call sites: yes → +0.10
- CLAUDE.md confirms architecture: yes → +0.05
- **Final: 0.85 (HIGH)**
