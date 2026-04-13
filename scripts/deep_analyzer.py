#!/usr/bin/env python3
"""
Deep issue analyzer for fixpilot.

Extracts and follows all links inside a Jira issue:
- GCP Cloud Logging links → extracts filter, fetches logs
- BigQuery queries → extracts SQL for context
- Screenshots/images → paths for Claude vision analysis
- Confluence pages → fetches page content
- GitHub PR/commit links → fetches diffs
- Linked Jira issues → fetches for context
- Video links → extracts URL (can't watch, but provides context)

Usage:
    python3 scripts/deep_analyzer.py analyze <ISSUE_KEY> [--path CONFIG_PATH]
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs, unquote

sys.path.insert(0, str(Path(__file__).parent))


# ── Link Extractors ──────────────────────────────────────────

def extract_all_links(text: str) -> list:
    """Extract all URLs from issue text (handles both markdown and ADF)."""
    if isinstance(text, dict):
        # ADF format — recursively extract from content tree
        return _extract_links_from_adf(text)
    # Plain text / markdown / HTML
    url_pattern = r'https?://[^\s<>"\')\]}]+'
    return list(set(re.findall(url_pattern, str(text))))


def _extract_links_from_adf(node: dict) -> list:
    """Recursively extract URLs from Atlassian Document Format."""
    links = []
    if not isinstance(node, dict):
        return links

    # Check marks for links
    for mark in node.get("marks", []):
        if mark.get("type") == "link":
            href = mark.get("attrs", {}).get("href", "")
            if href:
                links.append(href)

    # Check inline cards (smart links)
    if node.get("type") == "inlineCard":
        url = node.get("attrs", {}).get("url", "")
        if url:
            links.append(url)

    # Check media nodes (images/attachments)
    if node.get("type") == "media":
        media_id = node.get("attrs", {}).get("id", "")
        alt = node.get("attrs", {}).get("alt", "")
        if media_id:
            links.append(f"jira-attachment://{media_id}?alt={alt}")

    # Recurse into children
    for child in node.get("content", []):
        links.extend(_extract_links_from_adf(child))

    return links


# ── Link Classifiers ─────────────────────────────────────────

def classify_links(urls: list) -> dict:
    """Classify URLs by type for targeted analysis."""
    classified = {
        "gcp_logs": [],
        "bigquery": [],
        "screenshots": [],
        "jira_attachments": [],
        "confluence": [],
        "github_prs": [],
        "github_commits": [],
        "jira_issues": [],
        "videos": [],
        "other": [],
    }

    for url in urls:
        parsed = urlparse(url)
        domain = parsed.hostname or ""
        path = parsed.path or ""

        if "console.cloud.google.com/logs" in url:
            classified["gcp_logs"].append(url)
        elif "console.cloud.google.com/bigquery" in url or "bigquery" in path:
            classified["bigquery"].append(url)
        elif url.startswith("jira-attachment://"):
            classified["jira_attachments"].append(url)
        elif any(url.lower().endswith(ext) for ext in [".png", ".jpg", ".jpeg", ".gif", ".webp"]):
            classified["screenshots"].append(url)
        elif "atlassian.net/wiki" in url or "confluence" in domain:
            classified["confluence"].append(url)
        elif ("github.com" in domain and "/pull/" in path):
            classified["github_prs"].append(url)
        elif ("github.com" in domain and "/commit/" in path):
            classified["github_commits"].append(url)
        elif ("jira.com/browse/" in url or "atlassian.net/browse/" in url):
            classified["jira_issues"].append(url)
        elif any(vhost in domain for vhost in ["loom.com", "youtube.com", "youtu.be", "docs.google.com/videos", "vimeo.com"]):
            classified["videos"].append(url)
        else:
            classified["other"].append(url)

    return classified


# ── Link Analyzers ────────────────────────────────────────────

def analyze_gcp_log_link(url: str) -> dict:
    """Extract log filter and time range from a GCP Logging console URL."""
    parsed = urlparse(url)
    params = parse_qs(parsed.query)

    # GCP log URLs encode the query in the path fragment
    # Format: /logs/query;query=FILTER;timeRange=START/END
    fragment = parsed.fragment or parsed.path
    result = {"url": url, "type": "gcp_logs"}

    # Extract query filter
    query_match = re.search(r'query=([^;]+)', unquote(fragment))
    if query_match:
        result["filter"] = unquote(query_match.group(1))

    # Extract time range
    time_match = re.search(r'timeRange=([^;?]+)', unquote(fragment))
    if time_match:
        result["time_range"] = unquote(time_match.group(1))

    # Extract project
    project_match = re.search(r'project=([^&;]+)', url)
    if project_match:
        result["project"] = project_match.group(1)

    # Try to fetch actual logs if gcloud is available
    if result.get("filter") and result.get("project"):
        try:
            cmd = [
                "gcloud", "logging", "read",
                result["filter"],
                "--project", result["project"],
                "--limit", "10",
                "--format", "json",
            ]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            if r.returncode == 0 and r.stdout.strip():
                entries = json.loads(r.stdout)
                result["log_entries"] = entries[:5]  # Keep first 5
                result["fetched"] = True
            else:
                result["fetched"] = False
                result["fetch_error"] = r.stderr[:200] if r.stderr else "empty response"
        except Exception as e:
            result["fetched"] = False
            result["fetch_error"] = str(e)

    return result


def analyze_bigquery_content(text: str) -> list:
    """Extract BigQuery SQL queries from issue text."""
    queries = []
    # Match SQL-like blocks
    sql_patterns = [
        r'```(?:sql)?\s*(SELECT[\s\S]*?)```',  # Markdown code blocks
        r'<pre>(SELECT[\s\S]*?)</pre>',          # HTML pre blocks
        r'(SELECT\s+[\s\S]*?(?:LIMIT\s+\d+|$))', # Raw SQL
    ]
    for pattern in sql_patterns:
        matches = re.findall(pattern, str(text), re.IGNORECASE)
        for m in matches:
            clean = m.strip()
            if len(clean) > 20:  # Skip tiny fragments
                queries.append({"sql": clean, "tables": _extract_tables(clean)})
    return queries


def _extract_tables(sql: str) -> list:
    """Extract table references from SQL."""
    # Match FROM/JOIN clauses
    table_pattern = r'(?:FROM|JOIN)\s+`?([a-zA-Z0-9_.-]+(?:\.[a-zA-Z0-9_]+)*)`?'
    return list(set(re.findall(table_pattern, sql, re.IGNORECASE)))


def analyze_github_pr(url: str) -> dict:
    """Fetch PR details via gh CLI."""
    result = {"url": url, "type": "github_pr"}
    try:
        # Extract owner/repo and PR number
        match = re.search(r'github\.com/([^/]+/[^/]+)/pull/(\d+)', url)
        if not match:
            return result
        repo = match.group(1)
        pr_num = match.group(2)

        r = subprocess.run(
            ["gh", "pr", "view", pr_num, "--repo", repo,
             "--json", "title,body,state,files,headRefName"],
            capture_output=True, text=True, timeout=15,
        )
        if r.returncode == 0:
            data = json.loads(r.stdout)
            result["title"] = data.get("title")
            result["state"] = data.get("state")
            result["branch"] = data.get("headRefName")
            result["files"] = [f["path"] for f in data.get("files", [])]
            result["fetched"] = True
        else:
            result["fetched"] = False
    except Exception as e:
        result["fetched"] = False
        result["fetch_error"] = str(e)
    return result


def analyze_confluence_link(url: str, cloud_id: str = "") -> dict:
    """Extract Confluence page ID for MCP fetching."""
    result = {"url": url, "type": "confluence"}
    # Extract page ID from URL patterns:
    # /wiki/spaces/SPACE/pages/12345/Title
    # /wiki/x/shortcode
    page_match = re.search(r'/pages/(\d+)', url)
    if page_match:
        result["page_id"] = page_match.group(1)
    shortcode_match = re.search(r'/wiki/x/(\w+)', url)
    if shortcode_match:
        result["shortcode"] = shortcode_match.group(1)
    result["cloud_id"] = cloud_id
    # Actual content fetch happens via MCP: mcp__atlassian__getConfluencePage
    return result


# ── Full Analysis ─────────────────────────────────────────────

def deep_analyze(issue_data: dict, config: dict = None) -> dict:
    """Perform deep analysis of all links and embedded content in an issue."""
    config = config or {}

    # Combine all text sources
    description = issue_data.get("description", "")
    comments = issue_data.get("comments", [])
    all_text = str(description)
    for c in comments:
        if isinstance(c, dict):
            all_text += " " + str(c.get("body", ""))

    # Extract and classify links
    all_links = extract_all_links(description)
    for c in comments:
        if isinstance(c, dict):
            all_links.extend(extract_all_links(c.get("body", "")))

    classified = classify_links(list(set(all_links)))

    analysis = {
        "issue_key": issue_data.get("key", ""),
        "total_links": len(all_links),
        "classified": {k: len(v) for k, v in classified.items() if v},
        "gcp_logs": [],
        "bigquery_queries": [],
        "screenshots": classified.get("screenshots", []) + classified.get("jira_attachments", []),
        "confluence_pages": [],
        "github_prs": [],
        "linked_jira_issues": [],
        "videos": classified.get("videos", []),
        "error_patterns": [],
    }

    # Analyze GCP log links
    for url in classified.get("gcp_logs", []):
        analysis["gcp_logs"].append(analyze_gcp_log_link(url))

    # Extract BigQuery queries from text
    analysis["bigquery_queries"] = analyze_bigquery_content(all_text)

    # Analyze GitHub PRs
    for url in classified.get("github_prs", []):
        analysis["github_prs"].append(analyze_github_pr(url))

    # Prepare Confluence links for MCP fetching
    cloud_id = config.get("auth", {}).get("mcp", {}).get("atlassian_cloud_id", "")
    for url in classified.get("confluence", []):
        analysis["confluence_pages"].append(analyze_confluence_link(url, cloud_id))

    # Extract Jira issue keys from linked issues
    for url in classified.get("jira_issues", []):
        key_match = re.search(r'([A-Z]+-\d+)', url)
        if key_match:
            analysis["linked_jira_issues"].append(key_match.group(1))

    # Extract error patterns from all text
    error_patterns = re.findall(
        r'(?:error|exception|panic|fatal|failed|traceback|stack trace)[:\s]+([^\n]{10,200})',
        all_text, re.IGNORECASE,
    )
    analysis["error_patterns"] = list(set(error_patterns))[:10]

    return analysis


# ── Main ──────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 3:
        print("Usage: python3 scripts/deep_analyzer.py analyze <ISSUE_KEY> [--path CONFIG_PATH]")
        sys.exit(1)

    command = sys.argv[1]
    issue_key = sys.argv[2]

    path = None
    if "--path" in sys.argv:
        path = sys.argv[sys.argv.index("--path") + 1]

    config = {}
    try:
        from config_loader import load_config
        config = load_config(path)
    except Exception:
        pass

    if command == "analyze":
        # Load issue data
        issue_dir = Path(f".claude/fixpilot/issues/{issue_key}")
        issue_json = issue_dir / "issue.json"
        if not issue_json.exists():
            print(f"No issue data at {issue_json}. Run issue_tracker.py fetch first.")
            sys.exit(1)

        issue_data = json.loads(issue_json.read_text())
        result = deep_analyze(issue_data, config)

        # Write analysis
        output = issue_dir / "deep_analysis.json"
        output.write_text(json.dumps(result, indent=2, default=str))

        # Print summary
        print(f"\nDeep Analysis: {issue_key}")
        print(f"{'='*50}")
        print(f"Total links found: {result['total_links']}")
        if result["classified"]:
            print(f"Classified: {json.dumps(result['classified'])}")
        if result["gcp_logs"]:
            print(f"\nGCP Log Links: {len(result['gcp_logs'])}")
            for log in result["gcp_logs"]:
                fetched = "fetched" if log.get("fetched") else "not fetched"
                print(f"  - filter: {log.get('filter', '?')[:80]} ({fetched})")
        if result["bigquery_queries"]:
            print(f"\nBigQuery Queries: {len(result['bigquery_queries'])}")
            for q in result["bigquery_queries"]:
                print(f"  - tables: {', '.join(q['tables'])}")
                print(f"    SQL: {q['sql'][:100]}...")
        if result["screenshots"]:
            print(f"\nScreenshots/Images: {len(result['screenshots'])}")
            for s in result["screenshots"]:
                print(f"  - {s[:80]}")
        if result["confluence_pages"]:
            print(f"\nConfluence Pages: {len(result['confluence_pages'])}")
            for p in result["confluence_pages"]:
                print(f"  - page_id: {p.get('page_id', p.get('shortcode', '?'))}")
        if result["github_prs"]:
            print(f"\nGitHub PRs: {len(result['github_prs'])}")
            for pr in result["github_prs"]:
                print(f"  - {pr.get('title', '?')} ({pr.get('state', '?')})")
        if result["linked_jira_issues"]:
            print(f"\nLinked Jira Issues: {', '.join(result['linked_jira_issues'])}")
        if result["videos"]:
            print(f"\nVideos: {len(result['videos'])}")
            for v in result["videos"]:
                print(f"  - {v[:80]}")
        if result["error_patterns"]:
            print(f"\nError Patterns Extracted:")
            for e in result["error_patterns"][:5]:
                print(f"  - {e[:100]}")

        print(f"\nWritten to {output}")
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
