---
name: fp:monitor
description: Scan the configured issue tracker for open bugs and present a prioritized triage table. Use when you want to manually check for new bugs or test your fixpilot setup.
argument-hint: "[optional: project key e.g. SM, LIS, MRNA]"
allowed-tools: Bash, Read, Glob, Grep, mcp__atlassian__searchJiraIssuesUsingJql, mcp__atlassian__getAccessibleAtlassianResources, mcp__atlassian__getJiraIssue
user_invocable: true
---

# Bug Monitor

Scan your issue tracker for open bugs in "To Do" status and present a prioritized triage list.

## Step 1: Load Configuration

Read `fixpilot.yaml` from the repo root. If not found, tell the user to run `/fp:setup` first.

## Step 2: Fetch Open Bugs (MCP-first)

**If Atlassian MCP is available** (preferred — zero config for users):

1. Get cloud ID via `mcp__atlassian__getAccessibleAtlassianResources`
2. Search for bugs using `mcp__atlassian__searchJiraIssuesUsingJql`:
   - `cloudId`: from step 1
   - `jql`: from config `issue_tracker.jira.jql_filter`, or default: `project = <PROJECT> AND type = Bug AND status = "To Do" ORDER BY created DESC`
   - `fields`: `["summary", "status", "priority", "issuetype", "created", "assignee", "labels", "description"]`
   - `maxResults`: from config `schedule.max_bugs_per_run` or 10
   - `responseContentFormat`: `"markdown"`

**Fallback** (if MCP not available):
```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/issue_tracker.py scan
```

## Step 3: Present Results

Present all bugs in a table sorted by priority:

| # | Key | Priority | Summary | Status | Assignee | Created |
|---|-----|----------|---------|--------|----------|---------|

## Step 4: Triage Assessment

For each bug, provide a one-line triage:

- **Likely automatable** — has clear error message, stack trace, or specific repro steps
- **Needs human context** — vague description, requires domain knowledge, or design decision
- **Too risky** — touches excluded paths, requires schema changes, or involves auth

## Step 5: Next Steps

Ask the user which bugs they want to investigate further:
- "Run `/fp:rca <KEY>` to analyze root cause"
- "Run `/fp:fix <KEY>` to attempt an automated fix"
