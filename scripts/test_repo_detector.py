#!/usr/bin/env python3
"""Unit tests for repo_detector.py"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from repo_detector import extract_file_paths, extract_service_names, detect_repo


class TestExtractFilePaths(unittest.TestCase):
    def test_go_file_with_line(self):
        text = "Error at internal/api/server.go:145"
        paths = extract_file_paths(text)
        self.assertIn("internal/api/server.go:145", paths)

    def test_python_file(self):
        text = "File src/app/views/vform/branding.py:210"
        paths = extract_file_paths(text)
        self.assertTrue(any("branding.py" in p for p in paths))

    def test_typescript_file(self):
        text = "at listing-monitor-table.component.ts:55"
        paths = extract_file_paths(text)
        self.assertTrue(any(".component.ts" in p for p in paths))

    def test_internal_path(self):
        text = "panic in internal/seo/workflow/workflow.go"
        paths = extract_file_paths(text)
        self.assertTrue(any("internal/" in p for p in paths))

    def test_no_paths(self):
        text = "Something went wrong with the application"
        paths = extract_file_paths(text)
        self.assertEqual(len(paths), 0)

    def test_multiple_paths(self):
        text = "Error in server.go:10 called from handler.go:20"
        paths = extract_file_paths(text)
        self.assertTrue(len(paths) >= 2)


class TestExtractServiceNames(unittest.TestCase):
    def test_service_mention(self):
        text = "Error in OrderService when processing payment"
        names = extract_service_names(text)
        self.assertTrue(any("orderservice" in n for n in names))

    def test_handler_mention(self):
        text = "from BrandingHandler at line 50"
        names = extract_service_names(text)
        self.assertTrue(any("brandinghandler" in n for n in names))

    def test_no_service(self):
        text = "The page is not loading correctly"
        names = extract_service_names(text)
        self.assertEqual(len(names), 0)


class TestDetectRepo(unittest.TestCase):
    def _make_config(self):
        return {
            "workspace": {
                "path": "/tmp/nonexistent",
                "repos": [
                    {"name": "backend", "path": "backend", "test_command": "go test ./...", "build_command": "go build ./...", "git_remote": "https://github.com/acme/backend.git"},
                    {"name": "frontend", "path": "frontend", "test_command": "npm test", "build_command": "npm run build", "git_remote": "https://github.com/acme/frontend.git"},
                    {"name": "MS", "path": "MS", "test_command": "pytest", "build_command": "echo ok", "git_remote": "https://github.com/acme/MS.git"},
                ],
            }
        }

    def test_repo_name_in_text(self):
        issue = {"title": "Bug in MS repo", "description": "The MS service is failing", "labels": []}
        result = detect_repo(issue, self._make_config())
        self.assertEqual(result["repo_name"], "MS")

    def test_remote_slug_in_text(self):
        issue = {"title": "Backend crash", "description": "The backend service returned 500", "labels": []}
        result = detect_repo(issue, self._make_config())
        self.assertEqual(result["repo_name"], "backend")

    def test_go_stack_trace_matches_go_repo(self):
        issue = {"title": "nil pointer", "description": "goroutine 1 panic at internal/handler.go:42", "labels": []}
        result = detect_repo(issue, self._make_config())
        # Should match backend (Go repo) due to Go stack trace pattern
        self.assertEqual(result["repo_name"], "backend")

    def test_label_match(self):
        issue = {"title": "Bug", "description": "Something broke", "labels": ["frontend"]}
        result = detect_repo(issue, self._make_config())
        self.assertEqual(result["repo_name"], "frontend")

    def test_no_match_returns_none(self):
        issue = {"title": "Bug", "description": "Something broke", "labels": []}
        result = detect_repo(issue, self._make_config())
        self.assertIsNone(result["repo_name"])
        self.assertEqual(result["confidence"], "low")

    def test_no_repos_configured(self):
        issue = {"title": "Bug", "description": "Error", "labels": []}
        result = detect_repo(issue, {"workspace": {"repos": []}})
        self.assertIsNone(result["repo_name"])

    def test_candidates_sorted_by_score(self):
        issue = {"title": "MS backend error", "description": "MS service in backend crashed", "labels": []}
        result = detect_repo(issue, self._make_config())
        scores = [c["score"] for c in result["candidates"]]
        self.assertEqual(scores, sorted(scores, reverse=True))


if __name__ == "__main__":
    unittest.main()
