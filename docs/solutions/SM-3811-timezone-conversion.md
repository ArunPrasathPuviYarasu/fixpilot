---
issue_key: SM-3811
problem_type: logic_error
category: timezone
repo: ai-assistants-config
confidence: 0.80
resolution: prompt_change
files_changed: 2
rework_count: 2
rework_reasons: [modified_generated_file, wrong_repo]
---

# SM-3811: Timezone conversion in AI content creator scheduling

## Problem
AI assistant sends user's local time with Z suffix (UTC) when scheduling posts. "3pm IST" becomes `2026-04-07T15:00:00Z` — the backend treats this as 3pm UTC, scheduling 5.5 hours late for IST users.

## Root Cause
The `SocialPostPublishing` prompt never instructs the AI to convert user times to UTC. The `schedule_at` field requires UTC but the prompt says "use the user's specified future datetime" without mentioning conversion.

## Fix
Added CRITICAL timezone handling section to `SocialPostPublishing.demo.md` and `SocialPostPublishing.prod.md` with:
- Explicit rule: schedule_at MUST always be UTC
- 3-step process: determine timezone → convert to UTC → set field
- Examples table (IST, EDT, BST conversions)

## Lessons Learned
1. **Never modify generated files** — first attempt edited `mcp.go` (DO NOT EDIT header). Wasted time.
2. **Fix in the correct repo** — the bug is in AI behavior, so fix the AI prompt. Not the backend.
3. **A prompt change is a valid fix** — zero code deploy, immediate effect, simplest correct approach.
