#!/usr/bin/env python3
"""
Notification adapters for fixpilot.

Supports: Slack, Microsoft Teams, Google Chat — all via incoming webhooks.
Python stdlib only (urllib.request, json).

Usage:
    python3 scripts/notifier.py <event> [args...] [--path CONFIG_PATH]
    python3 scripts/notifier.py test <type> [--path CONFIG_PATH]

Events:
    scan_complete <total_bugs> <queued_count> <needs_human_count>
    pr_created <issue_key> <pr_url> <rca_summary>
    fix_failed <issue_key> <failure_reason>
"""

import json
import os
import sys
import urllib.request
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config_loader import load_config


class NotifierAdapter:
    """Base class for notification adapters."""

    def send(self, webhook_url: str, event: str, payload: dict) -> bool:
        raise NotImplementedError

    def _post(self, url: str, body: dict) -> bool:
        data = json.dumps(body).encode()
        req = urllib.request.Request(url, data=data, method="POST")
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.status in (200, 201, 204)
        except urllib.error.HTTPError as e:
            print(f"Webhook failed ({e.code}): {e.read().decode()[:500]}", file=sys.stderr)
            return False
        except Exception as e:
            print(f"Webhook failed: {e}", file=sys.stderr)
            return False


class SlackNotifier(NotifierAdapter):
    """Slack Block Kit webhook."""

    def send(self, webhook_url: str, event: str, payload: dict) -> bool:
        blocks = self._build_blocks(event, payload)
        mentions = payload.get("_mentions", [])
        if mentions:
            mention_text = " ".join(f"<@{m.lstrip('@')}>" for m in mentions)
            blocks.append({"type": "section", "text": {"type": "mrkdwn", "text": f"cc {mention_text}"}})
        return self._post(webhook_url, {"blocks": blocks, "text": payload.get("fallback", f"fixpilot: {event}")})

    def _build_blocks(self, event: str, p: dict) -> list:
        if event == "scan_complete":
            return [
                {"type": "header", "text": {"type": "plain_text", "text": "FixPilot — Scan Complete"}},
                {"type": "section", "text": {"type": "mrkdwn", "text": (
                    f"*Total bugs found:* {p.get('total_bugs', 0)}\n"
                    f"*Queued for auto-fix:* {p.get('queued_count', 0)}\n"
                    f"*Needs human review:* {p.get('needs_human_count', 0)}"
                )}},
            ]
        elif event == "pr_created":
            return [
                {"type": "header", "text": {"type": "plain_text", "text": f"FixPilot — PR Created for {p.get('issue_key', '?')}"}},
                {"type": "section", "text": {"type": "mrkdwn", "text": (
                    f"*Issue:* <{p.get('jira_url', '#')}|{p.get('issue_key', '?')}>\n"
                    f"*Summary:* {p.get('summary', 'N/A')}\n"
                    f"*RCA:* {p.get('rca_summary', 'N/A')}\n"
                    f"*PR:* <{p.get('pr_url', '#')}|View Pull Request>\n"
                    f"*Repo:* {p.get('repo', 'N/A')} | *Files Changed:* {p.get('files_changed', '?')} | *Tests:* {p.get('tests', '?')}"
                )}},
            ]
        elif event == "fix_failed":
            return [
                {"type": "header", "text": {"type": "plain_text", "text": f"FixPilot — Fix Failed for {p.get('issue_key', '?')}"}},
                {"type": "section", "text": {"type": "mrkdwn", "text": (
                    f"*Issue:* {p.get('issue_key', '?')}\n"
                    f"*Reason:* {p.get('failure_reason', 'Unknown')}\n"
                    f"_This bug needs manual investigation._"
                )}},
            ]
        elif event == "needs_human":
            return [
                {"type": "header", "text": {"type": "plain_text", "text": f"FixPilot — Human Review Needed: {p.get('issue_key', '?')}"}},
                {"type": "section", "text": {"type": "mrkdwn", "text": (
                    f"*Issue:* {p.get('issue_key', '?')}\n"
                    f"*Summary:* {p.get('summary', 'N/A')}\n"
                    f"*Reason:* {p.get('reason', 'Cannot be auto-fixed')}\n"
                    f"*Suggested Owner:* {p.get('suggested_owner', 'unassigned')}\n"
                    f"*Jira:* <{p.get('url', '#')}|View Issue>"
                )}},
            ]
        return [{"type": "section", "text": {"type": "mrkdwn", "text": f"Unknown event: {event}"}}]


class TeamsNotifier(NotifierAdapter):
    """Microsoft Teams Adaptive Card webhook."""

    def send(self, webhook_url: str, event: str, payload: dict) -> bool:
        card = self._build_card(event, payload)
        mentions = payload.get("_mentions", [])
        if mentions:
            # Add @mention entities to the adaptive card
            mention_text = ", ".join(f"<at>{m}</at>" for m in mentions)
            card["body"].append({"type": "TextBlock", "text": f"cc {mention_text}", "isSubtle": True})
            card["msteams"] = {"entities": [
                {"type": "mention", "text": f"<at>{m}</at>", "mentioned": {"id": m, "name": m}}
                for m in mentions
            ]}
        body = {
            "type": "message",
            "attachments": [{
                "contentType": "application/vnd.microsoft.card.adaptive",
                "contentUrl": None,
                "content": card,
            }],
        }
        return self._post(webhook_url, body)

    def _build_card(self, event: str, p: dict) -> dict:
        title = {
            "scan_complete": "FixPilot — Scan Complete",
            "pr_created": f"FixPilot — PR Created for {p.get('issue_key', '?')}",
            "fix_failed": f"FixPilot — Fix Failed for {p.get('issue_key', '?')}",
            "needs_human": f"FixPilot — Human Review: {p.get('issue_key', '?')}",
        }.get(event, f"FixPilot — {event}")

        body_items = [{"type": "TextBlock", "text": title, "weight": "Bolder", "size": "Medium"}]

        if event == "scan_complete":
            body_items.append({"type": "FactSet", "facts": [
                {"title": "Total bugs", "value": str(p.get("total_bugs", 0))},
                {"title": "Queued for fix", "value": str(p.get("queued_count", 0))},
                {"title": "Needs human", "value": str(p.get("needs_human_count", 0))},
            ]})
        elif event == "pr_created":
            body_items.append({"type": "FactSet", "facts": [
                {"title": "Issue", "value": p.get("issue_key", "?")},
                {"title": "Summary", "value": p.get("summary", "N/A")},
                {"title": "RCA", "value": p.get("rca_summary", "N/A")},
                {"title": "Repo", "value": p.get("repo", "N/A")},
                {"title": "Files Changed", "value": str(p.get("files_changed", "?"))},
                {"title": "Tests", "value": p.get("tests", "?")},
            ]})
            body_items.append({"type": "ActionSet", "actions": [
                {"type": "Action.OpenUrl", "title": "View PR", "url": p.get("pr_url", "#")},
                {"type": "Action.OpenUrl", "title": "View Jira Issue", "url": p.get("jira_url", "#")},
            ]})
        elif event == "fix_failed":
            body_items.append({"type": "FactSet", "facts": [
                {"title": "Issue", "value": p.get("issue_key", "?")},
                {"title": "Reason", "value": p.get("failure_reason", "Unknown")},
            ]})
            body_items.append({"type": "TextBlock", "text": "This bug needs manual investigation.", "isSubtle": True})
        elif event == "needs_human":
            body_items.append({"type": "FactSet", "facts": [
                {"title": "Issue", "value": p.get("issue_key", "?")},
                {"title": "Summary", "value": p.get("summary", "N/A")},
                {"title": "Reason", "value": p.get("reason", "Cannot be auto-fixed")},
                {"title": "Suggested Owner", "value": p.get("suggested_owner", "unassigned")},
            ]})
            if p.get("url"):
                body_items.append({"type": "ActionSet", "actions": [
                    {"type": "Action.OpenUrl", "title": "View in Jira", "url": p["url"]},
                ]})

        return {
            "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
            "type": "AdaptiveCard",
            "version": "1.4",
            "body": body_items,
        }


class GoogleChatNotifier(NotifierAdapter):
    """Google Chat Cards v1 webhook."""

    def send(self, webhook_url: str, event: str, payload: dict) -> bool:
        card = self._build_card(event, payload)
        mentions = payload.get("_mentions", [])
        if mentions:
            mention_text = " ".join(f"<users/{m}>" for m in mentions)
            card["sections"][0]["widgets"].append(
                {"textParagraph": {"text": f"cc {mention_text}"}}
            )
        return self._post(webhook_url, {"cards": [card]})

    def _build_card(self, event: str, p: dict) -> dict:
        title = {
            "scan_complete": "FixPilot — Scan Complete",
            "pr_created": f"PR Created for {p.get('issue_key', '?')}",
            "fix_failed": f"Fix Failed for {p.get('issue_key', '?')}",
            "needs_human": f"Human Review: {p.get('issue_key', '?')}",
        }.get(event, f"FixPilot — {event}")

        widgets = []
        if event == "scan_complete":
            widgets.append({"textParagraph": {"text": (
                f"<b>Total bugs:</b> {p.get('total_bugs', 0)}<br>"
                f"<b>Queued for fix:</b> {p.get('queued_count', 0)}<br>"
                f"<b>Needs human:</b> {p.get('needs_human_count', 0)}"
            )}})
        elif event == "pr_created":
            widgets.append({"textParagraph": {"text": (
                f"<b>Issue:</b> <a href=\"{p.get('jira_url', '#')}\">{p.get('issue_key', '?')}</a><br>"
                f"<b>Summary:</b> {p.get('summary', 'N/A')}<br>"
                f"<b>RCA:</b> {p.get('rca_summary', 'N/A')}<br>"
                f"<b>PR:</b> <a href=\"{p.get('pr_url', '#')}\">View Pull Request</a><br>"
                f"<b>Repo:</b> {p.get('repo', 'N/A')} | <b>Files:</b> {p.get('files_changed', '?')} | <b>Tests:</b> {p.get('tests', '?')}"
            )}})
        elif event == "fix_failed":
            widgets.append({"textParagraph": {"text": (
                f"<b>Issue:</b> {p.get('issue_key', '?')}<br>"
                f"<b>Reason:</b> {p.get('failure_reason', 'Unknown')}<br>"
                f"<i>This bug needs manual investigation.</i>"
            )}})
        elif event == "needs_human":
            widgets.append({"textParagraph": {"text": (
                f"<b>Issue:</b> {p.get('issue_key', '?')}<br>"
                f"<b>Summary:</b> {p.get('summary', 'N/A')}<br>"
                f"<b>Reason:</b> {p.get('reason', 'Cannot be auto-fixed')}<br>"
                f"<b>Suggested Owner:</b> {p.get('suggested_owner', 'unassigned')}<br>"
                f"<b>Jira:</b> <a href=\"{p.get('url', '#')}\">View Issue</a>"
            )}})

        return {"header": {"title": title, "subtitle": "fixpilot"}, "sections": [{"widgets": widgets}]}


ADAPTERS = {
    "slack": SlackNotifier,
    "teams": TeamsNotifier,
    "google_chat": GoogleChatNotifier,
}


def _get_notifications_for_project(config: dict, project_key: str) -> list:
    """Get notification configs for a specific project from teams config.
    Falls back to top-level notifications if no team match."""
    teams = config.get("teams", [])
    for team in teams:
        if team.get("project") == project_key:
            return team.get("notifications", [])
    # Fallback to top-level notifications
    return config.get("notifications", [])


def send_notification(config: dict, event: str, payload: dict):
    """Send notification to the correct team's channels based on the bug's project.
    Routes to team-specific channels if teams config exists, otherwise falls back to global."""
    project_key = payload.get("_project", "")
    notifications = _get_notifications_for_project(config, project_key)
    if not notifications:
        # Try global fallback
        notifications = config.get("notifications", [])
    if not notifications:
        print("No notification channels configured", file=sys.stderr)
        return

    for notif_config in notifications:
        subscribed_events = notif_config.get("on_events", [])
        if event not in subscribed_events:
            continue

        notif_type = notif_config["type"]
        webhook_env = notif_config["webhook_env"]
        webhook_url = os.environ.get(webhook_env, "")
        channel = notif_config.get("channel", "")
        mentions = notif_config.get("mention", [])

        if not webhook_url:
            print(f"WARNING: {webhook_env} env var not set, skipping {notif_type}", file=sys.stderr)
            continue

        # Inject channel and mention info into payload
        payload["_channel"] = channel
        payload["_mentions"] = mentions

        adapter = ADAPTERS.get(notif_type)
        if not adapter:
            print(f"WARNING: Unknown notification type: {notif_type}", file=sys.stderr)
            continue

        success = adapter().send(webhook_url, event, payload)
        status = "sent" if success else "FAILED"
        print(f"Notification {status}: {notif_type} ({event})")


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/notifier.py <event> [args...] [--path CONFIG_PATH]")
        print("       python3 scripts/notifier.py test <type> [--path CONFIG_PATH]")
        sys.exit(1)

    command = sys.argv[1]

    path = None
    if "--path" in sys.argv:
        idx = sys.argv.index("--path")
        if idx + 1 < len(sys.argv):
            path = sys.argv[idx + 1]

    config = load_config(path)

    if command == "test":
        # Test a specific notification type
        if len(sys.argv) < 3:
            print("Usage: python3 scripts/notifier.py test <slack|teams|google_chat>")
            sys.exit(1)
        notif_type = sys.argv[2]
        test_payload = {
            "total_bugs": 3,
            "queued_count": 1,
            "needs_human_count": 2,
            "fallback": "fixpilot test notification",
        }
        # Find the matching notification config
        for notif_config in config.get("notifications", []):
            if notif_config["type"] == notif_type:
                webhook_url = os.environ.get(notif_config["webhook_env"], "")
                if not webhook_url:
                    print(f"ERROR: {notif_config['webhook_env']} env var not set")
                    sys.exit(1)
                adapter = ADAPTERS[notif_type]()
                success = adapter.send(webhook_url, "scan_complete", test_payload)
                if success:
                    print(f"Test notification sent to {notif_type}")
                    sys.exit(0)
                else:
                    print(f"Test notification FAILED for {notif_type}")
                    sys.exit(1)
        print(f"No {notif_type} notification configured in fixpilot.yaml")
        sys.exit(1)

    elif command == "scan_complete":
        total = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        queued = int(sys.argv[3]) if len(sys.argv) > 3 else 0
        needs_human = int(sys.argv[4]) if len(sys.argv) > 4 else 0
        send_notification(config, "scan_complete", {
            "total_bugs": total, "queued_count": queued, "needs_human_count": needs_human,
        })

    elif command == "pr_created":
        issue_key = sys.argv[2] if len(sys.argv) > 2 else "?"
        pr_url = sys.argv[3] if len(sys.argv) > 3 else "#"
        rca = sys.argv[4] if len(sys.argv) > 4 else "N/A"
        send_notification(config, "pr_created", {
            "issue_key": issue_key, "pr_url": pr_url, "rca_summary": rca,
        })

    elif command == "fix_failed":
        issue_key = sys.argv[2] if len(sys.argv) > 2 else "?"
        reason = sys.argv[3] if len(sys.argv) > 3 else "Unknown"
        send_notification(config, "fix_failed", {
            "issue_key": issue_key, "failure_reason": reason,
        })

    else:
        print(f"Unknown event: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
