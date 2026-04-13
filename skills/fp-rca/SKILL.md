---
name: fp:rca
description: Analyze a specific bug for root cause by cross-referencing the issue description, stack traces, production logs, and codebase. Use when you have a bug ID and want to understand what caused it.
argument-hint: "<issue-key e.g. SM-3550, MRNA-2289>"
allowed-tools: Bash, Read, Glob, Grep, mcp__atlassian__getJiraIssue, mcp__atlassian__searchJiraIssuesUsingJql, mcp__atlassian__getAccessibleAtlassianResources, mcp__atlassian__getConfluencePage
user_invocable: true
---

# Bug Root Cause Analysis

Hypothesis-driven root cause analysis. Forms theories before touching code, tests each with failing tests, and assigns numeric confidence scores.

## References

- `references/confidence-calibration.md` — HIGH (0.80+), MODERATE (0.60-0.79), LOW (<0.60)
- `references/hypothesis-driven-investigation.md` — 4-phase investigation: extract evidence → form hypotheses → test hypotheses → confirm root cause

## Arguments

`$ARGUMENTS` should be an issue key (e.g., `LIS-2619`, `#42`).

## Step 1: Fetch Issue Details (MCP-first)

**If Atlassian MCP is available:**
Use `mcp__atlassian__getJiraIssue` with:
- `cloudId`: get from `mcp__atlassian__getAccessibleAtlassianResources` if not cached
- `issueIdOrKey`: the issue key from arguments
- `fields`: `["summary", "description", "status", "priority", "comment", "assignee", "labels", "created", "updated"]`
- `responseContentFormat`: `"markdown"`

**Fallback:**
```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/issue_tracker.py fetch <ISSUE_KEY>
```

## Step 2: Deep Analysis — Follow ALL Links

Run the deep analyzer to extract and follow every link in the issue:

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/deep_analyzer.py analyze <ISSUE_KEY>
```

Read `.claude/fixpilot/issues/<KEY>/deep_analysis.json` for:

### GCP Logging Links
If the issue contains GCP log URLs (e.g., `console.cloud.google.com/logs/query;...`):
- The analyzer extracts the log filter and project ID
- If `gcloud` CLI is available, it fetches actual log entries
- Read the fetched logs for real stack traces and error context

### Screenshots & Images
If the issue has screenshots or Jira attachments:
- Use the Read tool to view them (Claude's vision capability)
- Extract error messages, UI state, and stack traces from screenshots
- This often reveals errors not mentioned in the text description

### BigQuery Queries
If the issue contains SQL queries (for data investigation):
- Extract the SQL and identify which tables/columns are involved
- This reveals the data model and helps understand the bug's scope

### Confluence Pages
If linked Confluence pages exist:
- Use `mcp__atlassian__getConfluencePage` with the page ID from deep analysis
- Read for architecture context, design decisions, or known issues

### GitHub PRs / Commits
If related PRs or commits are linked:
- The analyzer fetches PR title, state, and changed files via `gh` CLI
- Read to understand what recent changes may have caused the bug

### Linked Jira Issues
If other Jira issues are linked:
- Fetch them via MCP for additional context (related bugs, parent stories)

## Step 3: Extract Clues

Combine all sources — issue text + deep analysis results:
1. **Error messages** — from description, logs, screenshots, comments
2. **Stack traces** — from description, GCP logs, screenshots
3. **Reproduction steps** — from description, video links
4. **Data context** — from BigQuery queries, log entries
5. **Architecture context** — from Confluence pages, linked PRs
6. **Environment** — prod vs staging, affected accounts
7. **Frequency** — from log entry count and timestamps

## Step 4: Detect Target Repo

Read `fixpilot.yaml` for workspace config, then:
```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/repo_detector.py detect <ISSUE_KEY>
```

If detection confidence is low, use clues from deep analysis (file paths from GCP logs, changed files from linked PRs) to search multiple repos.

## Step 5: Pull Production Logs (if configured)

If `log_sources` in config AND deep analysis didn't already fetch logs:
```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/log_fetcher.py search "<error_pattern>"
```

## Step 5: Search the Codebase

In the detected repo:
1. **Grep for error strings** — find where errors are raised/logged
2. **Grep for function names** from stack traces
3. **Read surrounding code** — understand logic and edge cases
4. **Trace call chain** — from error to entry point
5. **Check git log** — was this code recently changed?

## Step 6: Identify Root Cause

Classify: null/nil reference, off-by-one, race condition, type mismatch, logic error, missing error handling, missing validation, configuration, external dependency.

## Step 7: Present RCA Report

```markdown
## Root Cause Analysis: <ISSUE_KEY>

**Bug:** <one-line summary>
**Root Cause Category:** <category>
**Target Repo:** <repo name> (confidence: high/medium/low)
**Confidence:** High / Medium / Low

### Evidence Sources
- Issue description: ✓
- GCP Logs: ✓ fetched / ✗ not available
- Screenshots: ✓ 2 analyzed / ✗ none
- Confluence: ✓ 1 page / ✗ none
- Linked PRs: ✓ 1 PR / ✗ none
- Linked Issues: ✓ 2 related / ✗ none

### What Happens
<2-3 sentences>

### Why It Happens
<2-3 sentences with file:line references>

### Affected Code
- `path/to/file:line` — <what's wrong>

### Suggested Fix
<1-3 sentences>

### Risk Assessment
- **Fix complexity:** Simple / Moderate / Complex
- **Blast radius:** <what could be affected>

### Verdict: FIX IT / SKIP

**Default is FIX IT.** You are a staff developer. You attempt the fix.

**FIX IT** (attempt everything):
- Has stack trace → trace the code → fix
- Vague description → pull logs, read screenshots, search code → fix
- Performance issue → profile code path, optimize → fix
- Multiple causes → try each with failing tests → fix the one that reproduces
- Complex multi-file change → implement it all → guardrails enforce limits
- Needs domain knowledge → read Confluence, linked stories, test names → fix
- → Proceed to `/fp:fix <KEY>`

**SKIP** (only 2 valid reasons — everything else is FIX IT):
- External dependency outage — third-party API is genuinely down on THEIR side, zero code to change in any repo
- Business decision — two equally valid approaches, needs product owner to choose

**NOT valid skip reasons (dig deeper — these are code bugs):**
- "Infrastructure" — Redis OOM from bad TTL? Fix the TTL/cleanup code. Pod crash? Fix error handling.
- "Data fix" — bad data means code allowed it. Fix the validation/migration code.
- "Team is handling it" — if In Progress >2 weeks, they're stuck. Read comments, find the code blocker, fix it.
- "Migration issue" — migration code IS code. Fix the early-exit condition, missing retry, or wrong type.
- → Notify with `needs_human` event ONLY for the 2 valid reasons above
```

Save RCA to `.claude/fixpilot/issues/<KEY>/rca.md`.

**If FIX IT:** Proceed directly to `/fp:fix <KEY>`.
**If SKIP:** Save to `.claude/fixpilot/skipped/<KEY>.md` and notify via `needs_human` event with specific reason.
