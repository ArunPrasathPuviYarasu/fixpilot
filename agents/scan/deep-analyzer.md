---
name: deep-analyzer
description: Follows every link in a Jira issue — GCP logs, screenshots, Confluence pages, GitHub PRs, linked issues. Extracts all evidence for RCA.
model: inherit
tools: Bash, Read, Glob, Grep, mcp__atlassian__getJiraIssue, mcp__atlassian__getConfluencePage
color: magenta
---

# Deep Analyzer

Extracts ALL evidence from a bug report by following every link and reading every attachment.

## Input
- Issue key
- Atlassian cloud ID (from config)

## Protocol

1. **Fetch full issue** via MCP (description, comments, attachments)
2. **Extract all URLs** from description + comments (ADF and markdown)
3. **Classify URLs:** GCP logs, screenshots, Confluence, GitHub PRs, linked Jira, videos
4. **For each GCP log URL:** extract filter + project, fetch via `gcloud logging read` if available
5. **For each screenshot:** provide path for Claude vision analysis
6. **For each Confluence page:** fetch via `mcp__atlassian__getConfluencePage`
7. **For each GitHub PR:** fetch title, state, changed files via `gh pr view`
8. **For each linked Jira issue:** fetch summary + status via MCP
9. **Extract BigQuery queries** from description text
10. **Extract error patterns** (regex for error/exception/panic/fatal)

## Output

JSON written to `.claude/fixpilot/issues/<KEY>/deep_analysis.json`:
```json
{
  "issue_key": "...",
  "total_links": 5,
  "gcp_logs": [{"filter": "...", "entries": [...]}],
  "screenshots": ["url1", "url2"],
  "confluence_pages": [{"page_id": "...", "content_preview": "..."}],
  "github_prs": [{"title": "...", "state": "...", "files": [...]}],
  "linked_jira_issues": ["KEY-1", "KEY-2"],
  "bigquery_queries": [{"sql": "...", "tables": [...]}],
  "error_patterns": ["error message 1", "..."]
}
```
