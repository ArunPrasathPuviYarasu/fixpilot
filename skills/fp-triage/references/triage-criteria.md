# Triage Decision Criteria

## Default: FIX IT

Everything is FIX IT unless one of the 2 SKIP reasons applies.

## SKIP Reasons (only 2)

1. **External outage** — third-party API genuinely down on THEIR side. Confirmed in comments/status page.
2. **Business decision** — two equally valid approaches, needs product owner to choose direction.

## NOT Valid Skip Reasons

| Reason given | Why it's wrong | What to do instead |
|-------------|---------------|-------------------|
| "Infrastructure" | Redis OOM from bad TTL IS code | Fix the TTL/cleanup code |
| "Data fix" | Bad data means code allowed it | Fix the validation/migration code |
| "Team is handling it" | In Progress >2 weeks = stuck | Read comments, find the code blocker |
| "Migration issue" | Migration code IS code | Fix the early-exit, missing retry |
| "Vague description" | Pull the logs, read screenshots | Search for described behavior in code |
| "No stack trace" | Fetch GCP logs, read screenshots | They often contain errors not in text |
| "Multiple causes" | Write failing test for each | The one that reproduces IS the cause |
| "Too complex" | Guardrails enforce limits | Implement it, limits catch overreach |

## Priority Factors

| Factor | Weight |
|--------|--------|
| Customer-facing bug (users affected NOW) | Highest |
| Security issue (credential exposure, injection) | Highest |
| Critical priority in Jira | High |
| Data corruption/loss risk | High |
| Major priority in Jira | Medium |
| UI cosmetic issue | Low |
| Internal tooling bug | Low |
