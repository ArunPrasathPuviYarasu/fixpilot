#!/usr/bin/env python3
"""
Log analysis adapters for fixpilot.

Fetches production logs to enrich RCA with real error context.
Supports: GCP Cloud Logging, Datadog, AWS CloudWatch.

Usage:
    python3 scripts/log_fetcher.py search <error_pattern> [--path CONFIG_PATH]
    python3 scripts/log_fetcher.py test-connection [--path CONFIG_PATH]
"""

import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from config_loader import load_config


class LogAdapter:
    """Base class for log source adapters."""

    def search(self, pattern: str, config: dict, source_config: dict) -> list:
        raise NotImplementedError

    def test_connection(self, config: dict, source_config: dict) -> bool:
        raise NotImplementedError

    def _normalize(self, timestamp, severity, message, trace=None, metadata=None) -> dict:
        return {
            "timestamp": timestamp or "",
            "severity": severity or "UNKNOWN",
            "message": message or "",
            "trace": trace or "",
            "metadata": metadata or {},
        }


class GCPLoggingAdapter(LogAdapter):
    """GCP Cloud Logging via gcloud CLI."""

    def search(self, pattern: str, config: dict, source_config: dict) -> list:
        project = source_config.get("project_id", "")
        log_filter = source_config.get("log_filter", "severity>=ERROR")
        lookback = source_config.get("lookback_hours", 24)

        since = (datetime.now(timezone.utc) - timedelta(hours=lookback)).strftime("%Y-%m-%dT%H:%M:%SZ")

        full_filter = f'{log_filter} AND textPayload:"{pattern}" AND timestamp>="{since}"'

        cmd = [
            "gcloud", "logging", "read", full_filter,
            "--project", project,
            "--format", "json",
            "--limit", "50",
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            print(f"gcloud logging failed: {result.stderr[:500]}", file=sys.stderr)
            return []

        entries = json.loads(result.stdout) if result.stdout.strip() else []
        results = []
        for entry in entries:
            results.append(self._normalize(
                timestamp=entry.get("timestamp"),
                severity=entry.get("severity"),
                message=entry.get("textPayload", entry.get("jsonPayload", {}).get("message", "")),
                trace=entry.get("trace"),
                metadata={
                    "resource": entry.get("resource", {}).get("type"),
                    "labels": entry.get("labels", {}),
                },
            ))
        return results

    def test_connection(self, config: dict, source_config: dict) -> bool:
        project = source_config.get("project_id", "")
        result = subprocess.run(
            ["gcloud", "logging", "read", "severity>=ERROR", "--project", project, "--limit", "1", "--format", "json"],
            capture_output=True, text=True, timeout=30,
        )
        return result.returncode == 0


class DatadogAdapter(LogAdapter):
    """Datadog Logs Search API."""

    API_URL = "https://api.datadoghq.com/api/v2/logs/events/search"

    def search(self, pattern: str, config: dict, source_config: dict) -> list:
        api_key = os.environ.get(source_config.get("env_api_key", ""), "")
        app_key = os.environ.get(source_config.get("env_app_key", ""), "")
        if not api_key or not app_key:
            print("Datadog API key or app key not set", file=sys.stderr)
            return []

        lookback = source_config.get("lookback_hours", 24)
        since = (datetime.now(timezone.utc) - timedelta(hours=lookback)).isoformat()

        service_filter = source_config.get("service_filter", "")
        query = f'status:error "{pattern}"'
        if service_filter:
            query += f" service:{service_filter}"

        body = json.dumps({
            "filter": {"query": query, "from": since, "to": "now"},
            "sort": "-timestamp",
            "page": {"limit": 50},
        }).encode()

        import urllib.request
        req = urllib.request.Request(self.API_URL, data=body, method="POST")
        req.add_header("Content-Type", "application/json")
        req.add_header("DD-API-KEY", api_key)
        req.add_header("DD-APPLICATION-KEY", app_key)

        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode())
        except Exception as e:
            print(f"Datadog search failed: {e}", file=sys.stderr)
            return []

        results = []
        for event in data.get("data", []):
            attrs = event.get("attributes", {})
            results.append(self._normalize(
                timestamp=attrs.get("timestamp"),
                severity=attrs.get("status", "error"),
                message=attrs.get("message", ""),
                trace=attrs.get("attributes", {}).get("error", {}).get("stack", ""),
                metadata={"service": attrs.get("service"), "host": attrs.get("host")},
            ))
        return results

    def test_connection(self, config: dict, source_config: dict) -> bool:
        api_key = os.environ.get(source_config.get("env_api_key", ""), "")
        app_key = os.environ.get(source_config.get("env_app_key", ""), "")
        if not api_key or not app_key:
            return False
        import urllib.request
        req = urllib.request.Request("https://api.datadoghq.com/api/v1/validate")
        req.add_header("DD-API-KEY", api_key)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status == 200
        except Exception:
            return False


class CloudWatchAdapter(LogAdapter):
    """AWS CloudWatch Logs via aws CLI."""

    def search(self, pattern: str, config: dict, source_config: dict) -> list:
        log_group = source_config.get("log_group", "")
        lookback = source_config.get("lookback_hours", 24)

        start_ms = int((datetime.now(timezone.utc) - timedelta(hours=lookback)).timestamp() * 1000)
        end_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

        cmd = [
            "aws", "logs", "filter-log-events",
            "--log-group-name", log_group,
            "--filter-pattern", f'"{pattern}"',
            "--start-time", str(start_ms),
            "--end-time", str(end_ms),
            "--limit", "50",
            "--output", "json",
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            print(f"aws logs failed: {result.stderr[:500]}", file=sys.stderr)
            return []

        data = json.loads(result.stdout) if result.stdout.strip() else {}
        results = []
        for event in data.get("events", []):
            results.append(self._normalize(
                timestamp=datetime.fromtimestamp(event.get("timestamp", 0) / 1000, tz=timezone.utc).isoformat(),
                severity="ERROR",
                message=event.get("message", ""),
                metadata={"log_stream": event.get("logStreamName")},
            ))
        return results

    def test_connection(self, config: dict, source_config: dict) -> bool:
        log_group = source_config.get("log_group", "")
        result = subprocess.run(
            ["aws", "logs", "describe-log-groups", "--log-group-name-prefix", log_group, "--limit", "1"],
            capture_output=True, text=True, timeout=15,
        )
        return result.returncode == 0


ADAPTERS = {
    "gcp_logging": GCPLoggingAdapter,
    "datadog": DatadogAdapter,
    "cloudwatch": CloudWatchAdapter,
}


def search_all_sources(config: dict, pattern: str) -> list:
    """Search all configured log sources for the given pattern."""
    log_sources = config.get("log_sources", [])
    if not log_sources:
        return []

    all_results = []
    for source_config in log_sources:
        source_type = source_config.get("type")
        adapter_cls = ADAPTERS.get(source_type)
        if not adapter_cls:
            print(f"Unknown log source type: {source_type}", file=sys.stderr)
            continue

        adapter = adapter_cls()
        results = adapter.search(pattern, config, source_config)
        for r in results:
            r["source"] = source_type
        all_results.extend(results)

    # Sort by timestamp descending
    all_results.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    return all_results


def main():
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/log_fetcher.py [search|test-connection] [pattern] [--path CONFIG_PATH]")
        sys.exit(1)

    command = sys.argv[1]
    path = None
    if "--path" in sys.argv:
        idx = sys.argv.index("--path")
        if idx + 1 < len(sys.argv):
            path = sys.argv[idx + 1]

    config = load_config(path)

    if command == "search":
        if len(sys.argv) < 3:
            print("Usage: python3 scripts/log_fetcher.py search <error_pattern>")
            sys.exit(1)
        pattern = sys.argv[2]
        results = search_all_sources(config, pattern)

        # Write results
        state_dir = Path(".claude/fixpilot")
        state_dir.mkdir(parents=True, exist_ok=True)
        output_path = state_dir / "log-results.json"
        output_path.write_text(json.dumps(results, indent=2, default=str))

        print(f"Found {len(results)} log entries. Written to {output_path}")
        print(json.dumps(results, indent=2, default=str))

    elif command == "test-connection":
        log_sources = config.get("log_sources", [])
        if not log_sources:
            print("No log sources configured")
            sys.exit(0)

        for source_config in log_sources:
            source_type = source_config.get("type")
            adapter_cls = ADAPTERS.get(source_type)
            if not adapter_cls:
                print(f"Unknown: {source_type}")
                continue
            success = adapter_cls().test_connection(config, source_config)
            status = "OK" if success else "FAILED"
            print(f"{source_type}: {status}")

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


if __name__ == "__main__":
    main()
