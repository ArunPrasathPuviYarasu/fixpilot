#!/usr/bin/env python3
"""
Issue tracker adapters for fixpilot.

Supports: Jira, Linear, GitHub Issues.
All use Python stdlib only (urllib.request, json) — zero pip dependencies.

Usage:
    python3 scripts/issue_tracker.py scan [--path CONFIG_PATH]
    python3 scripts/issue_tracker.py fetch <ISSUE_KEY> [--path CONFIG_PATH]
    python3 scripts/issue_tracker.py test-connection [--path CONFIG_PATH]
"""

import base64
import json
import os
import subprocess
import sys
import urllib.request
import urllib.error
from pathlib import Path

# Import config loader from same directory
sys.path.insert(0, str(Path(__file__).parent))
from config_loader import load_config


class IssueTrackerAdapter:
    """Base class for issue tracker adapters."""

    def scan(self, config: dict) -> list:
        raise NotImplementedError

    def fetch(self, issue_key: str, config: dict) -> dict:
        raise NotImplementedError

    def test_connection(self, config: dict) -> bool:
        raise NotImplementedError

    def _normalize(self, key, title, priority, created, assignee, labels, description, url) -> dict:
        return {
            "key": key,
            "title": title,
            "priority": priority or "unknown",
            "created": created or "",
            "assignee": assignee or "unassigned",
            "labels": labels or [],
            "description": description or "",
            "url": url or "",
        }


class JiraAdapter(IssueTrackerAdapter):
    """Jira REST API v3 adapter."""

    LAST_SCAN_FILE = Path(".claude/fixpilot/last-scan.json")

    def _get_last_scan_time(self) -> str:
        """Get the timestamp of the last scan. Returns Jira datetime format or empty string."""
        try:
            if self.LAST_SCAN_FILE.exists():
                data = json.loads(self.LAST_SCAN_FILE.read_text())
                return data.get("last_scan", "")
        except (json.JSONDecodeError, IOError):
            pass
        return ""

    def _save_scan_time(self):
        """Save current time as last scan timestamp."""
        from datetime import datetime, timezone
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        self.LAST_SCAN_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.LAST_SCAN_FILE.write_text(json.dumps({"last_scan": now}))

    def _auth_header(self, config: dict) -> str:
        jira_cfg = config["issue_tracker"]["jira"]
        email = os.environ.get(jira_cfg["env_email"], "")
        token = os.environ.get(jira_cfg["env_token"], "")
        if not email or not token:
            raise EnvironmentError(
                f"Missing env vars: {jira_cfg['env_email']} and/or {jira_cfg['env_token']}"
            )
        creds = base64.b64encode(f"{email}:{token}".encode()).decode()
        return f"Basic {creds}"

    def _base_url(self, config: dict) -> str:
        """Return the Jira API base URL. Prefers cloud API if cloud_id is available."""
        # Cloud API (works with both MCP and API token auth)
        cloud_id = config.get("auth", {}).get("mcp", {}).get("atlassian_cloud_id", "")
        if cloud_id:
            return f"https://api.atlassian.com/ex/jira/{cloud_id}"
        # Direct instance URL fallback
        domain = config["issue_tracker"]["jira"].get("domain", "")
        if "." in domain:
            return f"https://{domain}"
        return f"https://{domain}.atlassian.net"

    def _request(self, url: str, config: dict) -> dict:
        req = urllib.request.Request(url)
        req.add_header("Authorization", self._auth_header(config))
        req.add_header("Accept", "application/json")
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())

    def _post_request(self, url: str, body: dict, config: dict) -> dict:
        data = json.dumps(body).encode()
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("Authorization", self._auth_header(config))
        req.add_header("Accept", "application/json")
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())

    def scan(self, config: dict) -> list:
        jira_cfg = config["issue_tracker"]["jira"]
        project = jira_cfg.get("project", "")
        # Build JQL: use custom filter if provided, otherwise default based on project
        jql = jira_cfg.get("jql_filter", "")
        if not jql:
            # Build project clause
            if isinstance(project, list):
                project_clause = f"project in ({', '.join(project)})"
            elif project:
                project_clause = f"project = {project}"
            else:
                project_clause = ""

            # Check last scan time — only fetch bugs created since then
            last_scan = self._get_last_scan_time()
            time_clause = f" AND created >= \"{last_scan}\"" if last_scan else ""

            if project_clause:
                jql = f"{project_clause} AND type = Bug AND status = 'To Do'{time_clause} ORDER BY created DESC"
            else:
                jql = f"type = Bug AND status = 'To Do'{time_clause} ORDER BY created DESC"
        base = self._base_url(config)
        # Use the new /rest/api/3/search/jql endpoint (POST) — Atlassian deprecated GET /rest/api/3/search
        url = f"{base}/rest/api/3/search/jql"
        body = {
            "jql": jql,
            "maxResults": 50,
            "fields": ["summary", "priority", "created", "assignee", "labels", "description", "comment"],
        }

        data = self._post_request(url, body, config)
        results = []
        for issue in data.get("issues", []):
            fields = issue.get("fields", {})
            priority = fields.get("priority", {})
            assignee = fields.get("assignee", {})
            results.append(self._normalize(
                key=issue["key"],
                title=fields.get("summary", ""),
                priority=priority.get("name") if priority else None,
                created=fields.get("created"),
                assignee=assignee.get("displayName") if assignee else None,
                labels=fields.get("labels", []),
                description=fields.get("description", ""),
                url=f"{base}/browse/{issue['key']}",
            ))
        # Save scan timestamp so next run only fetches newer bugs
        self._save_scan_time()
        return results

    def fetch(self, issue_key: str, config: dict) -> dict:
        base = self._base_url(config)
        url = f"{base}/rest/api/3/issue/{issue_key}?expand=renderedFields"
        data = self._request(url, config)
        fields = data.get("fields", {})
        rendered = data.get("renderedFields", {})

        # Fetch comments
        comments = []
        for c in fields.get("comment", {}).get("comments", []):
            comments.append({
                "author": c.get("author", {}).get("displayName", "unknown"),
                "created": c.get("created", ""),
                "body": c.get("body", ""),
            })

        return {
            "key": issue_key,
            "title": fields.get("summary", ""),
            "description": rendered.get("description", fields.get("description", "")),
            "priority": fields.get("priority", {}).get("name"),
            "status": fields.get("status", {}).get("name"),
            "labels": fields.get("labels", []),
            "assignee": fields.get("assignee", {}).get("displayName") if fields.get("assignee") else None,
            "created": fields.get("created"),
            "updated": fields.get("updated"),
            "comments": comments,
            "url": f"{base}/browse/{issue_key}",
        }

    def test_connection(self, config: dict) -> bool:
        try:
            base = self._base_url(config)
            self._request(f"{base}/rest/api/3/myself", config)
            return True
        except Exception as e:
            print(f"Jira connection failed: {e}", file=sys.stderr)
            return False


class LinearAdapter(IssueTrackerAdapter):
    """Linear GraphQL API adapter."""

    API_URL = "https://api.linear.app/graphql"

    def _token(self, config: dict) -> str:
        env_var = config["issue_tracker"]["linear"]["env_token"]
        token = os.environ.get(env_var, "")
        if not token:
            raise EnvironmentError(f"Missing env var: {env_var}")
        return token

    def _graphql(self, query: str, variables: dict, config: dict) -> dict:
        body = json.dumps({"query": query, "variables": variables}).encode()
        req = urllib.request.Request(self.API_URL, data=body, method="POST")
        req.add_header("Authorization", self._token(config))
        req.add_header("Content-Type", "application/json")
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())

    def scan(self, config: dict) -> list:
        linear_cfg = config["issue_tracker"]["linear"]
        team = linear_cfg["team"]
        labels = linear_cfg.get("label_filter", ["bug"])

        query = """
        query($teamKey: String!, $labels: [String!]) {
            issues(filter: {
                team: { key: { eq: $teamKey } }
                labels: { name: { in: $labels } }
                state: { type: { nin: ["completed", "canceled"] } }
            }, first: 50) {
                nodes {
                    identifier
                    title
                    priority
                    createdAt
                    assignee { name }
                    labels { nodes { name } }
                    description
                    url
                }
            }
        }
        """
        data = self._graphql(query, {"teamKey": team, "labels": labels}, config)
        results = []
        for issue in data.get("data", {}).get("issues", {}).get("nodes", []):
            priority_map = {0: "No priority", 1: "Urgent", 2: "High", 3: "Medium", 4: "Low"}
            results.append(self._normalize(
                key=issue["identifier"],
                title=issue["title"],
                priority=priority_map.get(issue.get("priority"), "unknown"),
                created=issue.get("createdAt"),
                assignee=issue.get("assignee", {}).get("name") if issue.get("assignee") else None,
                labels=[l["name"] for l in issue.get("labels", {}).get("nodes", [])],
                description=issue.get("description", ""),
                url=issue.get("url", ""),
            ))
        return results

    def fetch(self, issue_key: str, config: dict) -> dict:
        query = """
        query($id: String!) {
            issue(id: $id) {
                identifier
                title
                description
                priority
                state { name }
                labels { nodes { name } }
                assignee { name }
                createdAt
                updatedAt
                comments { nodes { body createdAt user { name } } }
                url
            }
        }
        """
        data = self._graphql(query, {"id": issue_key}, config)
        issue = data.get("data", {}).get("issue", {})
        comments = [
            {"author": c.get("user", {}).get("name", "unknown"), "created": c.get("createdAt"), "body": c.get("body")}
            for c in issue.get("comments", {}).get("nodes", [])
        ]
        return {
            "key": issue.get("identifier"),
            "title": issue.get("title"),
            "description": issue.get("description", ""),
            "priority": issue.get("priority"),
            "status": issue.get("state", {}).get("name"),
            "labels": [l["name"] for l in issue.get("labels", {}).get("nodes", [])],
            "assignee": issue.get("assignee", {}).get("name") if issue.get("assignee") else None,
            "created": issue.get("createdAt"),
            "updated": issue.get("updatedAt"),
            "comments": comments,
            "url": issue.get("url", ""),
        }

    def test_connection(self, config: dict) -> bool:
        try:
            data = self._graphql("{ viewer { id name } }", {}, config)
            return "data" in data and "viewer" in data["data"]
        except Exception as e:
            print(f"Linear connection failed: {e}", file=sys.stderr)
            return False


class GitHubIssuesAdapter(IssueTrackerAdapter):
    """GitHub Issues adapter using gh CLI."""

    def _gh(self, args: list) -> str:
        result = subprocess.run(["gh"] + args, capture_output=True, text=True, timeout=30)
        if result.returncode != 0:
            raise RuntimeError(f"gh command failed: {result.stderr}")
        return result.stdout

    def scan(self, config: dict) -> list:
        gh_cfg = config["issue_tracker"]["github_issues"]
        repo = gh_cfg["repo"]
        labels = gh_cfg.get("labels", ["bug"])
        state = gh_cfg.get("state", "open")

        label_args = []
        for label in labels:
            label_args.extend(["--label", label])

        output = self._gh([
            "issue", "list",
            "--repo", repo,
            "--state", state,
            *label_args,
            "--json", "number,title,labels,assignees,createdAt,body,url",
            "--limit", "50",
        ])
        issues = json.loads(output) if output.strip() else []
        results = []
        for issue in issues:
            assignees = issue.get("assignees", [])
            results.append(self._normalize(
                key=f"#{issue['number']}",
                title=issue["title"],
                priority="unknown",  # GitHub Issues don't have priority
                created=issue.get("createdAt"),
                assignee=assignees[0].get("login") if assignees else None,
                labels=[l.get("name", "") for l in issue.get("labels", [])],
                description=issue.get("body", ""),
                url=issue.get("url", ""),
            ))
        return results

    def fetch(self, issue_key: str, config: dict) -> dict:
        gh_cfg = config["issue_tracker"]["github_issues"]
        repo = gh_cfg["repo"]
        number = issue_key.lstrip("#")

        output = self._gh([
            "issue", "view", number,
            "--repo", repo,
            "--json", "number,title,body,labels,assignees,createdAt,state,comments,url",
        ])
        issue = json.loads(output)
        comments = [
            {"author": c.get("author", {}).get("login", "unknown"), "created": c.get("createdAt"), "body": c.get("body")}
            for c in issue.get("comments", [])
        ]
        return {
            "key": f"#{issue['number']}",
            "title": issue["title"],
            "description": issue.get("body", ""),
            "priority": "unknown",
            "status": issue.get("state", "open"),
            "labels": [l.get("name", "") for l in issue.get("labels", [])],
            "assignee": issue.get("assignees", [{}])[0].get("login") if issue.get("assignees") else None,
            "created": issue.get("createdAt"),
            "updated": None,
            "comments": comments,
            "url": issue.get("url", ""),
        }

    def test_connection(self, config: dict) -> bool:
        try:
            gh_cfg = config["issue_tracker"]["github_issues"]
            self._gh(["repo", "view", gh_cfg["repo"], "--json", "name"])
            return True
        except Exception as e:
            print(f"GitHub connection failed: {e}", file=sys.stderr)
            return False


ADAPTERS = {
    "jira": JiraAdapter,
    "linear": LinearAdapter,
    "github_issues": GitHubIssuesAdapter,
}


def get_adapter(config: dict) -> IssueTrackerAdapter:
    tracker_type = config["issue_tracker"]["type"]
    adapter_cls = ADAPTERS.get(tracker_type)
    if not adapter_cls:
        raise ValueError(f"Unknown issue tracker type: {tracker_type}")
    return adapter_cls()


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/issue_tracker.py [scan|fetch|test-connection] [ISSUE_KEY] [--path CONFIG_PATH]")
        sys.exit(1)

    command = sys.argv[1]
    path = None
    if "--path" in sys.argv:
        idx = sys.argv.index("--path")
        if idx + 1 < len(sys.argv):
            path = sys.argv[idx + 1]

    config = load_config(path)
    adapter = get_adapter(config)

    if command == "scan":
        results = adapter.scan(config)
        # Write to state directory
        state_dir = Path(".claude/fixpilot")
        state_dir.mkdir(parents=True, exist_ok=True)
        output_path = state_dir / "scan-results.json"
        output_path.write_text(json.dumps(results, indent=2, default=str))
        print(f"Found {len(results)} bugs. Results written to {output_path}")
        # Also print to stdout for skill consumption
        print(json.dumps(results, indent=2, default=str))

    elif command == "fetch":
        if len(sys.argv) < 3:
            print("Usage: python3 scripts/issue_tracker.py fetch <ISSUE_KEY>")
            sys.exit(1)
        issue_key = sys.argv[2]
        result = adapter.fetch(issue_key, config)

        # Write to issue directory
        state_dir = Path(f".claude/fixpilot/issues/{issue_key}")
        state_dir.mkdir(parents=True, exist_ok=True)

        # Write issue details
        issue_md = f"# {result['key']}: {result['title']}\n\n"
        issue_md += f"**Priority:** {result['priority']}\n"
        issue_md += f"**Status:** {result['status']}\n"
        issue_md += f"**Assignee:** {result['assignee']}\n"
        issue_md += f"**Labels:** {', '.join(result['labels'])}\n"
        issue_md += f"**Created:** {result['created']}\n"
        issue_md += f"**URL:** {result['url']}\n\n"
        issue_md += f"## Description\n\n{result['description']}\n"
        (state_dir / "issue.md").write_text(issue_md)

        # Write comments
        if result.get("comments"):
            comments_md = "# Comments\n\n"
            for c in result["comments"]:
                comments_md += f"### {c['author']} — {c['created']}\n\n{c['body']}\n\n---\n\n"
            (state_dir / "comments.md").write_text(comments_md)

        # Write raw JSON
        (state_dir / "issue.json").write_text(json.dumps(result, indent=2, default=str))

        print(f"Issue details written to {state_dir}/")
        print(json.dumps(result, indent=2, default=str))

    elif command == "test-connection":
        success = adapter.test_connection(config)
        if success:
            print(f"CONNECTION OK: {config['issue_tracker']['type']}")
            sys.exit(0)
        else:
            print(f"CONNECTION FAILED: {config['issue_tracker']['type']}")
            sys.exit(1)

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
