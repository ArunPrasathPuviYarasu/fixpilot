---
name: board-scanner
description: Scans configured issue tracker boards using 4-query protocol. Returns normalized bug list with metadata. No triage — just discovery.
model: inherit
tools: Bash, Read, mcp__atlassian__searchJiraIssuesUsingJql, mcp__atlassian__getAccessibleAtlassianResources
color: blue
---

# Board Scanner

Executes the 4-scan protocol against configured issue trackers. Returns raw bug data — does NOT triage.

## Input
- Config from `fixpilot.yaml` (projects, cloud ID, auth strategy)
- `processed.json` (already-handled bugs to exclude)

## Protocol

Execute 4 JQL queries in sequence:

1. **To Do bugs:** `project in (<PROJECTS>) AND type = Bug AND status = "To Do" ORDER BY priority ASC, created DESC`
2. **Stuck In Progress (>2 weeks):** `project in (<PROJECTS>) AND type = Bug AND status = "In Progress" AND updated <= -14d ORDER BY updated ASC`
3. **Recently Done (spot-check):** `project in (<PROJECTS>) AND type = Bug AND status = "Done" AND resolved >= -7d ORDER BY resolved DESC`
4. **All open bugs (catch mislabeled):** `project in (<PROJECTS>) AND type = Bug AND status not in ("Done", "Cancelled") ORDER BY created DESC`

For each bug: extract key, summary, status, priority, created, assignee, labels.
Filter out keys already in `processed.json`.

## Output

JSON array written to `.claude/fixpilot/scan-results.json`:
```json
[{
  "key": "SM-3550",
  "summary": "...",
  "status": "To Do",
  "priority": "Minor",
  "created": "2026-01-22",
  "assignee": "...",
  "labels": [],
  "scan_source": "todo|stuck_in_progress|recently_done|open"
}]
```
