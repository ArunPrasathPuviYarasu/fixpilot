#!/usr/bin/env python3
"""
Workaround scanner that outputs ticket keys to check via MCP.
Since Jira MCP JQL is broken, this generates a range of ticket keys
to probe. The actual MCP calls happen from Claude, not from Python.

Usage: python3 scripts/mcp_jira_scanner.py <PROJECT> <start> <end>
"""
import sys

if len(sys.argv) < 4:
    print("Usage: python3 scripts/mcp_jira_scanner.py <PROJECT> <start> <end>")
    sys.exit(1)

project = sys.argv[1]
start = int(sys.argv[2])
end = int(sys.argv[3])

for i in range(end, start - 1, -1):  # newest first
    print(f"{project}-{i}")
