#!/usr/bin/env python3
"""
Repo knowledge builder for fixpilot.

When a user configures their org, this script analyzes each repo to build
a knowledge profile: tech stack, structure, entry points, test patterns,
error handling patterns. This knowledge enables smarter RCA and fixing.

Works with both local repos and remote repos (via GitHub API).

Usage:
    python3 scripts/repo_knowledge.py analyze-local <repo_path>
    python3 scripts/repo_knowledge.py analyze-remote <owner/repo>
    python3 scripts/repo_knowledge.py analyze-all [--path CONFIG_PATH]
    python3 scripts/repo_knowledge.py show <repo_name> [--path CONFIG_PATH]
"""

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))


# ── Tech Stack Detection ─────────────────────────────────────

STACK_INDICATORS = {
    "go": {
        "files": ["go.mod", "go.sum"],
        "patterns": ["*.go"],
        "framework_files": {
            "temporal": ["**/temporal*.go", "**/workflow*.go"],
            "grpc": ["**/*.proto", "**/api_grpc*.go"],
            "gin": ["**/router.go"],
            "vstore": ["**/model.go"],  # Vendasta VStore
        },
    },
    "python": {
        "files": ["requirements.txt", "setup.py", "pyproject.toml", "Pipfile"],
        "patterns": ["*.py"],
        "framework_files": {
            "flask": ["**/app.py", "**/views/*.py"],
            "django": ["**/settings.py", "**/urls.py"],
            "fastapi": ["**/main.py"],
            "pytest": ["**/conftest.py", "**/test_*.py"],
        },
    },
    "typescript": {
        "files": ["tsconfig.json", "package.json"],
        "patterns": ["*.ts", "*.tsx"],
        "framework_files": {
            "angular": ["angular.json", "**/app.module.ts"],
            "react": ["**/App.tsx", "**/App.jsx"],
            "nextjs": ["next.config.*"],
            "nx": ["nx.json", "project.json"],
        },
    },
    "javascript": {
        "files": ["package.json"],
        "patterns": ["*.js", "*.jsx"],
        "framework_files": {
            "express": ["**/server.js", "**/app.js"],
            "react": ["**/App.jsx"],
        },
    },
    "java": {
        "files": ["pom.xml", "build.gradle"],
        "patterns": ["*.java"],
        "framework_files": {
            "spring": ["**/Application.java", "**/Controller.java"],
        },
    },
    "ruby": {
        "files": ["Gemfile", "Rakefile"],
        "patterns": ["*.rb"],
        "framework_files": {
            "rails": ["config/routes.rb", "app/controllers/"],
        },
    },
}


def _run(cmd: list, cwd: str = None, timeout: int = 10) -> str:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else ""
    except Exception:
        return ""


def _gh_api(endpoint: str) -> str:
    return _run(["gh", "api", endpoint, "--jq", "."])


def _count_files(repo_path: str, pattern: str) -> int:
    """Count files matching a glob pattern in a local repo."""
    result = _run(["git", "ls-files", pattern], cwd=repo_path)
    if not result:
        return 0
    return len(result.strip().split("\n"))


def _count_files_remote(repo: str, pattern: str) -> int:
    """Count files matching pattern in a remote repo via API."""
    # Use git tree API for accurate count
    result = _run([
        "gh", "api", f"/repos/{repo}/git/trees/HEAD?recursive=1",
        "--jq", f'[.tree[] | select(.path | test("{pattern}$"))] | length',
    ], timeout=15)
    try:
        return int(result)
    except (ValueError, TypeError):
        return 0


# ── Local Repo Analysis ──────────────────────────────────────

def analyze_local(repo_path: str) -> dict:
    """Build a knowledge profile for a locally cloned repo."""
    p = Path(repo_path)
    if not p.is_dir():
        return {"error": f"Not a directory: {repo_path}"}

    profile = {
        "name": p.name,
        "path": str(p),
        "scan_mode": "local",
        "tech_stack": {},
        "structure": {},
        "entry_points": [],
        "test_patterns": {},
        "error_patterns": [],
        "recent_contributors": [],
        "size": {},
    }

    # Detect primary language
    for lang, indicators in STACK_INDICATORS.items():
        for marker_file in indicators["files"]:
            if (p / marker_file).exists():
                profile["tech_stack"]["language"] = lang
                profile["tech_stack"]["marker"] = marker_file
                break
        if "language" in profile["tech_stack"]:
            break

    lang = profile["tech_stack"].get("language", "")

    # Count source files
    if lang:
        indicators = STACK_INDICATORS[lang]
        for pattern in indicators["patterns"]:
            count = _count_files(repo_path, pattern)
            profile["size"][pattern] = count

    # Detect frameworks
    frameworks = []
    if lang and "framework_files" in STACK_INDICATORS.get(lang, {}):
        for fw, fw_patterns in STACK_INDICATORS[lang]["framework_files"].items():
            for fp in fw_patterns:
                result = _run(["git", "ls-files", fp], cwd=repo_path)
                if result.strip():
                    frameworks.append(fw)
                    break
    profile["tech_stack"]["frameworks"] = list(set(frameworks))

    # Detect directory structure
    top_dirs = _run(["ls", "-d", "*/"], cwd=repo_path)
    if top_dirs:
        profile["structure"]["top_dirs"] = [d.rstrip("/") for d in top_dirs.split("\n") if d.strip()]

    # Detect entry points
    if lang == "go":
        main_files = _run(["git", "ls-files", "**/main.go", "cmd/**/main.go", "server/**/main.go"], cwd=repo_path)
        if main_files:
            profile["entry_points"] = [f.strip() for f in main_files.split("\n") if f.strip()]
    elif lang == "python":
        entry = _run(["git", "ls-files", "app.py", "main.py", "manage.py", "wsgi.py"], cwd=repo_path)
        if entry:
            profile["entry_points"] = [f.strip() for f in entry.split("\n") if f.strip()]
    elif lang in ("typescript", "javascript"):
        entry = _run(["git", "ls-files", "src/main.ts", "src/index.ts", "src/app.ts", "server.js"], cwd=repo_path)
        if entry:
            profile["entry_points"] = [f.strip() for f in entry.split("\n") if f.strip()]

    # Detect test patterns
    if lang == "go":
        test_count = _count_files(repo_path, "*_test.go")
        profile["test_patterns"] = {"framework": "go test", "test_files": test_count, "pattern": "*_test.go"}
    elif lang == "python":
        test_count = _count_files(repo_path, "test_*.py") + _count_files(repo_path, "*_test.py")
        has_pytest = (p / "conftest.py").exists() or (p / "pytest.ini").exists()
        profile["test_patterns"] = {
            "framework": "pytest" if has_pytest else "unittest",
            "test_files": test_count,
            "pattern": "test_*.py / *_test.py",
        }
    elif lang in ("typescript", "javascript"):
        test_count = _count_files(repo_path, "*.spec.ts") + _count_files(repo_path, "*.test.ts")
        has_jest = (p / "jest.config.js").exists() or (p / "jest.config.ts").exists()
        profile["test_patterns"] = {
            "framework": "jest" if has_jest else "unknown",
            "test_files": test_count,
            "pattern": "*.spec.ts / *.test.ts",
        }

    # Infer test command
    profile["test_command"] = _infer_test_command(lang, repo_path)
    profile["build_command"] = _infer_build_command(lang, repo_path)

    # Detect common error handling patterns
    if lang == "go":
        # Check for verrors, grpc errors, etc.
        verrors = _run(["git", "grep", "-l", "verrors.New"], cwd=repo_path)
        if verrors:
            profile["error_patterns"].append("verrors (Vendasta custom errors)")
        grpc_err = _run(["git", "grep", "-l", "status.Error"], cwd=repo_path)
        if grpc_err:
            profile["error_patterns"].append("gRPC status errors")
    elif lang == "python":
        custom_exc = _run(["git", "grep", "-l", "raise.*Error\\|raise.*Exception"], cwd=repo_path)
        if custom_exc:
            profile["error_patterns"].append("Custom exceptions")

    # Recent contributors (last 30 days)
    contributors = _run([
        "git", "log", "--since=30 days ago", "--format=%aN", "--no-merges",
    ], cwd=repo_path)
    if contributors:
        names = [n.strip() for n in contributors.split("\n") if n.strip()]
        # Count unique, sorted by frequency
        from collections import Counter
        counts = Counter(names)
        profile["recent_contributors"] = [
            {"name": name, "commits": count} for name, count in counts.most_common(5)
        ]

    # Config files that matter
    config_files = []
    for cf in ["Makefile", "Dockerfile", "docker-compose.yml", "cloudbuild.yaml",
               ".github/workflows", "microservice.yaml", "nx.json", "angular.json"]:
        if (p / cf).exists():
            config_files.append(cf)
    profile["structure"]["config_files"] = config_files

    # ── Coding Rules Extraction ───────────────────────────────
    # Read the repo's own coding standards so fixes follow them exactly
    profile["coding_rules"] = _extract_coding_rules(p, lang)

    # ── Local Run Profile ─────────────────────────────────────
    # Detect how to run this repo locally — dependencies, emulators, setup commands
    profile["local_run"] = _extract_local_run_profile(p, lang)

    return profile


def _extract_coding_rules(repo_path: Path, lang: str) -> dict:
    """Extract coding rules, conventions, and standards from the repo itself."""
    rules = {
        "claude_md": "",           # CLAUDE.md content (primary source of truth)
        "custom_rules": [],        # .claude/rules/*.md
        "lint_config": "",         # lint config file path
        "lint_command": "",        # how to run lint
        "architecture": "",        # layered architecture pattern
        "commit_format": "",       # conventional commits or other
        "error_handling": "",      # how errors are created/returned
        "test_conventions": "",    # test file naming, frameworks, mocking
        "import_conventions": "",  # import grouping, aliasing
        "generated_files": [],     # files marked as auto-generated (DO NOT EDIT)
    }

    # 1. Read CLAUDE.md — this is the primary source of coding rules
    claude_md = repo_path / "CLAUDE.md"
    if claude_md.exists():
        content = claude_md.read_text()
        rules["claude_md"] = content[:5000]  # Cap at 5KB

    # 2. Read .claude/rules/*.md for additional rules
    rules_dir = repo_path / ".claude" / "rules"
    if rules_dir.is_dir():
        for rule_file in sorted(rules_dir.glob("*.md")):
            rules["custom_rules"].append({
                "name": rule_file.stem,
                "content": rule_file.read_text()[:2000],
            })

    # 3. Detect lint config
    lint_configs = {
        "go": ["build/lint-ci-config.yaml", ".golangci.yml", ".golangci.yaml"],
        "python": [".flake8", "setup.cfg", "pyproject.toml", ".pylintrc"],
        "typescript": [".eslintrc.js", ".eslintrc.json", "eslint.config.js"],
        "javascript": [".eslintrc.js", ".eslintrc.json"],
    }
    for cfg_name in lint_configs.get(lang, []):
        cfg_path = repo_path / cfg_name
        if cfg_path.exists():
            rules["lint_config"] = cfg_name
            break

    # 4. Detect lint command from Makefile or CLAUDE.md
    if rules["claude_md"]:
        import re
        lint_match = re.search(r'(?:lint|golangci).*?`([^`]+)`', rules["claude_md"])
        if lint_match:
            rules["lint_command"] = lint_match.group(1)

    makefile = repo_path / "Makefile"
    if makefile.exists() and not rules["lint_command"]:
        mk_content = makefile.read_text()
        if "lint:" in mk_content:
            rules["lint_command"] = "make lint"

    # 5. Detect architecture pattern from CLAUDE.md or directory structure
    if "API -> Service -> Repository" in rules.get("claude_md", ""):
        rules["architecture"] = "layered: API -> Service -> Repository -> Model"
    elif "API -> Adapters -> Service" in rules.get("claude_md", ""):
        rules["architecture"] = "layered: API -> Adapters -> Service -> Repository -> Model"
    elif (repo_path / "internal").is_dir():
        rules["architecture"] = "Go internal packages (standard Go project layout)"

    # 6. Detect commit format
    last_commits = _run(["git", "log", "--oneline", "-10", "--no-merges"], cwd=str(repo_path))
    if last_commits:
        import re
        conventional = sum(1 for line in last_commits.split("\n")
                          if re.match(r'^[a-f0-9]+ (feat|fix|docs|refactor|perf|test|build|ci|chore)\(', line))
        if conventional >= 5:
            rules["commit_format"] = "Conventional Commits: <type>(<scope>): <subject>"
        else:
            rules["commit_format"] = "freeform (no strict convention detected)"

    # 7. Detect error handling conventions
    if lang == "go":
        verrors_count = _run(["git", "grep", "-c", "verrors.New"], cwd=str(repo_path))
        grpc_count = _run(["git", "grep", "-c", "status.Errorf"], cwd=str(repo_path))
        if verrors_count:
            rules["error_handling"] = "verrors.New(verrors.<Code>, msg) — Vendasta custom errors"
        elif grpc_count:
            rules["error_handling"] = "gRPC status.Errorf — standard gRPC errors"
        else:
            rules["error_handling"] = "fmt.Errorf / errors.New — standard Go errors"
    elif lang == "python":
        rules["error_handling"] = "raise CustomException — Python exceptions"

    # 8. Detect test conventions
    if lang == "go":
        # Check if repo uses testify, gomock, or standard testing
        testify = _run(["git", "grep", "-l", "testify/assert"], cwd=str(repo_path))
        gomock = _run(["git", "grep", "-l", "gomock.NewController\\|go.uber.org/mock"], cwd=str(repo_path))
        conventions = []
        if testify:
            conventions.append("testify/assert for assertions")
        if gomock:
            conventions.append("gomock for mocking")
        conventions.append("test files: *_test.go next to source")
        rules["test_conventions"] = "; ".join(conventions)
    elif lang == "python":
        rules["test_conventions"] = "pytest with fixtures; test files: test_*.py"
    elif lang == "typescript":
        rules["test_conventions"] = "Jest with spectator; test files: *.spec.ts"

    # 9. Detect import conventions from a sample file
    if lang == "go":
        # Check a few Go files for import grouping style
        sample = _run(["git", "ls-files", "internal/**/*.go"], cwd=str(repo_path))
        if sample:
            first_file = sample.split("\n")[0].strip()
            if first_file:
                content = _run(["head", "-30", first_file], cwd=str(repo_path))
                if 'vendasta' in content:
                    rules["import_conventions"] = "Grouped: stdlib | third-party | vendasta internal"

    # 10. Find auto-generated files (to avoid modifying them)
    generated = _run(["git", "grep", "-l", "DO NOT EDIT\\|generated by\\|Code generated"], cwd=str(repo_path))
    if generated:
        gen_files = [f.strip() for f in generated.split("\n") if f.strip() and "vendor/" not in f]
        rules["generated_files"] = gen_files[:20]  # Cap at 20

    return rules


def _extract_local_run_profile(repo_path: Path, lang: str) -> dict:
    """Detect how to run this repo locally — dependencies, emulators, setup commands."""
    profile = {
        "can_run_locally": False,
        "setup_command": "",
        "run_command": "",
        "dependencies": [],         # what the service needs (redis, temporal, postgres, etc.)
        "emulators_available": [],   # emulators configured in the repo
        "emulators_missing": [],     # needed but no config found
        "docker_compose": False,     # has docker-compose.yml
        "makefile_targets": [],      # relevant Makefile targets (up, run, start, setup)
        "ports": {},                 # service ports (grpc, http)
        "env_vars_needed": [],       # env vars needed for local run
        "local_run_docs": "",        # instructions from CLAUDE.md or README
    }

    p = repo_path

    # 1. Check docker-compose.yml — extract services
    compose_file = p / "docker-compose.yml"
    if not compose_file.exists():
        compose_file = p / "docker-compose.yaml"
    if compose_file.exists():
        profile["docker_compose"] = True
        content = compose_file.read_text()
        # Extract service images
        import re
        images = re.findall(r'image:\s*["\']?([^\s"\']+)', content)
        for img in images:
            img_lower = img.lower()
            if "redis" in img_lower:
                profile["dependencies"].append("redis")
                profile["emulators_available"].append("redis (docker-compose)")
            elif "postgres" in img_lower or "pg" in img_lower:
                profile["dependencies"].append("postgres")
                profile["emulators_available"].append("postgres (docker-compose)")
            elif "temporal" in img_lower:
                profile["dependencies"].append("temporal")
                profile["emulators_available"].append("temporal (docker-compose)")
            elif "pubsub" in img_lower or "emulator" in img_lower:
                profile["dependencies"].append("pubsub")
                profile["emulators_available"].append("pubsub-emulator (docker-compose)")
            elif "elastic" in img_lower:
                profile["dependencies"].append("elasticsearch")
                profile["emulators_available"].append("elasticsearch (docker-compose)")
            elif "mongo" in img_lower:
                profile["dependencies"].append("mongodb")
                profile["emulators_available"].append("mongodb (docker-compose)")

        # Extract ports
        ports = re.findall(r'(\d+):(\d+)', content)
        for host_port, container_port in ports:
            profile["ports"][host_port] = container_port

        profile["can_run_locally"] = True
        profile["setup_command"] = "docker-compose up -d"

    # 2. Check Makefile for relevant targets
    makefile = p / "Makefile"
    if makefile.exists():
        content = makefile.read_text()
        import re
        targets = re.findall(r'^([a-zA-Z_-]+):', content, re.MULTILINE)
        relevant = [t for t in targets if t.lower() in (
            "up", "down", "run", "start", "stop", "setup", "dev", "local",
            "start_pubsub", "start_temporal", "namespaces", "emulator",
            "docker-up", "docker-down", "compose-up", "compose-down",
        )]
        profile["makefile_targets"] = relevant
        if "up" in relevant or "run" in relevant or "start" in relevant:
            profile["can_run_locally"] = True
            profile["run_command"] = f"make {relevant[0]}"

    # 3. Check for GCP emulator configs
    for emulator_file in p.glob("*emulator*"):
        profile["emulators_available"].append(f"{emulator_file.name}")
    for emulator_file in p.glob("*pubsub*"):
        if "pubsub" not in str(profile["emulators_available"]):
            profile["dependencies"].append("pubsub")
            profile["emulators_available"].append(f"pubsub ({emulator_file.name})")

    # 4. Detect dependencies from code imports (Go)
    if lang == "go":
        # Check go.mod for common dependencies
        go_mod = p / "go.mod"
        if go_mod.exists():
            mod_content = go_mod.read_text()
            dep_map = {
                "go-redis": "redis",
                "redis": "redis",
                "temporal": "temporal",
                "pubsub": "pubsub",
                "elasticsearch": "elasticsearch",
                "elastic": "elasticsearch",
                "postgres": "postgres",
                "pgx": "postgres",
                "bigquery": "bigquery",
                "vstore": "vstore",
            }
            for pattern, dep in dep_map.items():
                if pattern in mod_content.lower() and dep not in profile["dependencies"]:
                    profile["dependencies"].append(dep)

    # 5. Detect dependencies from code imports (Python)
    elif lang == "python":
        requirements = p / "requirements.txt"
        if requirements.exists():
            req_content = requirements.read_text().lower()
            dep_map = {"redis": "redis", "psycopg": "postgres", "sqlalchemy": "postgres",
                       "celery": "redis", "elasticsearch": "elasticsearch", "pymongo": "mongodb"}
            for pattern, dep in dep_map.items():
                if pattern in req_content and dep not in profile["dependencies"]:
                    profile["dependencies"].append(dep)

    # 6. Check which dependencies have emulators vs which are missing
    for dep in profile["dependencies"]:
        has_emulator = any(dep in str(e).lower() for e in profile["emulators_available"])
        if not has_emulator:
            profile["emulators_missing"].append(dep)

    # 7. Extract local run docs from CLAUDE.md
    claude_md = p / "CLAUDE.md"
    if claude_md.exists():
        content = claude_md.read_text()
        import re
        # Find sections about local running
        local_sections = re.findall(
            r'(?:##\s*(?:Run|Local|Setup|Docker|Quick Start)[^\n]*\n)((?:(?!##).)*)',
            content, re.IGNORECASE | re.DOTALL
        )
        if local_sections:
            profile["local_run_docs"] = local_sections[0].strip()[:1000]

    # 8. Check for microservice.yaml (Vendasta-specific)
    ms_yaml = p / "microservice.yaml"
    if ms_yaml.exists():
        content = ms_yaml.read_text()
        import re
        # Extract ports
        grpc_port = re.search(r'grpc.*?port.*?(\d+)', content, re.IGNORECASE)
        http_port = re.search(r'http.*?port.*?(\d+)', content, re.IGNORECASE)
        if grpc_port:
            profile["ports"]["grpc"] = grpc_port.group(1)
        if http_port:
            profile["ports"]["http"] = http_port.group(1)

    # 9. Check for .env.example or .env.local.example
    for env_file in [".env.example", ".env.local.example", ".env.sample"]:
        env_path = p / env_file
        if env_path.exists():
            content = env_path.read_text()
            import re
            vars_found = re.findall(r'^([A-Z][A-Z0-9_]+)=', content, re.MULTILINE)
            profile["env_vars_needed"] = vars_found[:20]  # Cap at 20
            break

    # Deduplicate
    profile["dependencies"] = list(set(profile["dependencies"]))
    profile["emulators_available"] = list(set(profile["emulators_available"]))
    profile["emulators_missing"] = list(set(profile["emulators_missing"]))

    return profile


# ── Remote Repo Analysis ─────────────────────────────────────

def analyze_remote(repo: str) -> dict:
    """Build a knowledge profile for a remote repo via GitHub API."""
    profile = {
        "name": repo.split("/")[-1],
        "remote": repo,
        "scan_mode": "remote",
        "tech_stack": {},
        "structure": {},
        "entry_points": [],
        "test_patterns": {},
        "error_patterns": [],
        "recent_contributors": [],
        "size": {},
    }

    # Get repo metadata
    meta = _run(["gh", "api", f"/repos/{repo}",
                 "--jq", '{language: .language, size: .size, default_branch: .default_branch}'])
    if meta:
        try:
            meta_json = json.loads(meta)
            lang = (meta_json.get("language") or "").lower()
            profile["tech_stack"]["language"] = lang
            profile["size"]["kb"] = meta_json.get("size", 0)
            profile["structure"]["default_branch"] = meta_json.get("default_branch", "main")
        except json.JSONDecodeError:
            pass

    # Get languages breakdown
    langs = _run(["gh", "api", f"/repos/{repo}/languages", "--jq", "keys[]"], timeout=10)
    if langs:
        profile["tech_stack"]["all_languages"] = [l.strip() for l in langs.split("\n") if l.strip()]

    # Get directory structure (top level)
    tree = _run([
        "gh", "api", f"/repos/{repo}/contents",
        "--jq", '[.[] | select(.type == "dir") | .name]',
    ], timeout=10)
    if tree:
        try:
            profile["structure"]["top_dirs"] = json.loads(tree)
        except json.JSONDecodeError:
            pass

    # Check for key files
    lang = profile["tech_stack"].get("language", "")
    key_files = {
        "go": ["go.mod", "Makefile", "microservice.yaml", "cloudbuild.yaml"],
        "python": ["requirements.txt", "setup.py", "pyproject.toml", "Makefile"],
        "typescript": ["package.json", "tsconfig.json", "angular.json", "nx.json"],
    }
    found_files = []
    for f in key_files.get(lang, ["README.md"]):
        check = _run(["gh", "api", f"/repos/{repo}/contents/{f}", "--jq", ".name"], timeout=5)
        if check.strip():
            found_files.append(f)
    profile["structure"]["config_files"] = found_files

    # Infer test/build commands from language
    profile["test_command"] = _infer_test_command_from_lang(lang)
    profile["build_command"] = _infer_build_command_from_lang(lang)

    # Recent contributors
    contribs = _run([
        "gh", "api", f"/repos/{repo}/contributors?per_page=5",
        "--jq", '.[].login',
    ], timeout=10)
    if contribs:
        profile["recent_contributors"] = [
            {"name": n.strip()} for n in contribs.split("\n") if n.strip()
        ]

    return profile


# ── Command inference ─────────────────────────────────────────

def _infer_test_command(lang: str, repo_path: str) -> str:
    p = Path(repo_path)
    if lang == "go":
        if (p / "vendor").is_dir():
            return "go test -mod=vendor ./..."
        return "go test ./..."
    elif lang == "python":
        if (p / "conftest.py").exists() or (p / "pytest.ini").exists():
            return "python -m pytest"
        return "python -m unittest discover"
    elif lang in ("typescript", "javascript"):
        if (p / "nx.json").exists():
            return "npx nx affected:test"
        pkg = p / "package.json"
        if pkg.exists():
            try:
                pkg_data = json.loads(pkg.read_text())
                if "test" in pkg_data.get("scripts", {}):
                    return "npm test"
            except json.JSONDecodeError:
                pass
        return "npm test"
    elif lang == "java":
        if (p / "pom.xml").exists():
            return "mvn test"
        return "gradle test"
    return ""


def _infer_build_command(lang: str, repo_path: str) -> str:
    p = Path(repo_path)
    if lang == "go":
        if (p / "vendor").is_dir():
            return "go build -mod=vendor ./..."
        return "go build ./..."
    elif lang in ("typescript", "javascript"):
        if (p / "nx.json").exists():
            return "npx nx affected:build"
        return "npm run build"
    elif lang == "java":
        return "mvn compile"
    return ""


def _infer_test_command_from_lang(lang: str) -> str:
    return {"go": "go test ./...", "python": "python -m pytest",
            "typescript": "npm test", "javascript": "npm test",
            "java": "mvn test"}.get(lang, "")


def _infer_build_command_from_lang(lang: str) -> str:
    return {"go": "go build ./...", "typescript": "npm run build",
            "javascript": "npm run build", "java": "mvn compile"}.get(lang, "")


# ── Analyze All ───────────────────────────────────────────────

def analyze_all(config: dict) -> list:
    """Analyze all repos in the workspace config."""
    repos = config.get("workspace", {}).get("repos", [])
    workspace_path = config.get("workspace", {}).get("path", ".")
    profiles = []

    for repo_cfg in repos:
        name = repo_cfg.get("name", "")
        scan_mode = repo_cfg.get("scan_mode", "local")
        print(f"  Analyzing {name} ({scan_mode})...", file=sys.stderr)

        if scan_mode == "local":
            local_path = repo_cfg.get("path", name)
            full_path = os.path.join(workspace_path, local_path)
            profile = analyze_local(full_path)
        else:
            # Remote — extract owner/repo from git_remote
            remote = repo_cfg.get("git_remote", "")
            # https://github.com/owner/repo.git → owner/repo
            repo_slug = remote.replace("https://github.com/", "").replace(".git", "")
            if "/" in repo_slug:
                profile = analyze_remote(repo_slug)
            else:
                profile = {"name": name, "error": f"Can't parse git_remote: {remote}"}

        profiles.append(profile)

    return profiles


# ── Main ──────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print("Usage: python3 scripts/repo_knowledge.py [analyze-local|analyze-remote|analyze-all|show] <args>")
        sys.exit(1)

    command = sys.argv[1]
    output_dir = Path(".claude/fixpilot/knowledge")
    output_dir.mkdir(parents=True, exist_ok=True)

    if command == "analyze-local":
        if len(sys.argv) < 3:
            print("Usage: python3 scripts/repo_knowledge.py analyze-local <repo_path>")
            sys.exit(1)
        repo_path = sys.argv[2]
        profile = analyze_local(repo_path)
        out_file = output_dir / f"{profile['name']}.json"
        out_file.write_text(json.dumps(profile, indent=2))
        _print_profile(profile)
        print(f"\nWritten to {out_file}")

    elif command == "analyze-remote":
        if len(sys.argv) < 3:
            print("Usage: python3 scripts/repo_knowledge.py analyze-remote <owner/repo>")
            sys.exit(1)
        repo = sys.argv[2]
        profile = analyze_remote(repo)
        out_file = output_dir / f"{profile['name']}.json"
        out_file.write_text(json.dumps(profile, indent=2))
        _print_profile(profile)
        print(f"\nWritten to {out_file}")

    elif command == "analyze-all":
        path = None
        if "--path" in sys.argv:
            path = sys.argv[sys.argv.index("--path") + 1]
        from config_loader import load_config
        config = load_config(path)
        profiles = analyze_all(config)

        # Write individual profiles
        for p in profiles:
            out_file = output_dir / f"{p['name']}.json"
            out_file.write_text(json.dumps(p, indent=2))

        # Write summary
        summary = output_dir / "SUMMARY.md"
        summary.write_text(_build_summary_md(profiles))

        print(f"\nAnalyzed {len(profiles)} repos. Knowledge written to {output_dir}/")
        print(f"Summary: {summary}")

    elif command == "show":
        if len(sys.argv) < 3:
            print("Usage: python3 scripts/repo_knowledge.py show <repo_name>")
            sys.exit(1)
        name = sys.argv[2]
        profile_file = output_dir / f"{name}.json"
        if not profile_file.exists():
            print(f"No knowledge for repo '{name}'. Run analyze-local or analyze-remote first.")
            sys.exit(1)
        profile = json.loads(profile_file.read_text())
        _print_profile(profile)

    else:
        print(f"Unknown command: {command}")
        sys.exit(1)


def _print_profile(profile: dict):
    """Pretty-print a repo knowledge profile."""
    name = profile.get("name", "?")
    mode = profile.get("scan_mode", "?")
    lang = profile.get("tech_stack", {}).get("language", "unknown")
    frameworks = ", ".join(profile.get("tech_stack", {}).get("frameworks", [])) or "none detected"
    test_cmd = profile.get("test_command", "not configured")
    build_cmd = profile.get("build_command", "not configured")
    tests = profile.get("test_patterns", {})
    test_fw = tests.get("framework", "?")
    test_count = tests.get("test_files", 0)
    dirs = ", ".join(profile.get("structure", {}).get("top_dirs", [])[:8])
    configs = ", ".join(profile.get("structure", {}).get("config_files", []))
    entries = ", ".join(profile.get("entry_points", [])[:5]) or "not detected"
    errors = ", ".join(profile.get("error_patterns", [])) or "none detected"
    contribs = ", ".join(c["name"] for c in profile.get("recent_contributors", [])[:3]) or "none"

    print(f"""
╔══════════════════════════════════════════════════════
║ {name} ({mode})
╠══════════════════════════════════════════════════════
║ Language:      {lang}
║ Frameworks:    {frameworks}
║ Test Command:  {test_cmd}
║ Build Command: {build_cmd}
║ Test Framework:{test_fw} ({test_count} test files)
║ Entry Points:  {entries}
║ Error Patterns:{errors}
║ Top Dirs:      {dirs}
║ Config Files:  {configs}
║ Contributors:  {contribs}""")

    # Print local run profile if available
    local_run = profile.get("local_run", {})
    if local_run:
        can_run = "YES" if local_run.get("can_run_locally") else "NO"
        deps = ", ".join(local_run.get("dependencies", [])) or "none detected"
        emulators = ", ".join(local_run.get("emulators_available", [])) or "none"
        missing = ", ".join(local_run.get("emulators_missing", [])) or "none"
        setup = local_run.get("setup_command") or "not detected"
        run_cmd = local_run.get("run_command") or "not detected"
        make_targets = ", ".join(local_run.get("makefile_targets", [])) or "none"

        print(f"""║ ── Local Run ──────────────────────────────────
║ Can Run Locally: {can_run}
║ Dependencies:    {deps}
║ Emulators:       {emulators}
║ Missing:         {missing}
║ Setup:           {setup}
║ Run:             {run_cmd}
║ Make Targets:    {make_targets}""")

    print("╚══════════════════════════════════════════════════════")


def _build_summary_md(profiles: list) -> str:
    """Build a markdown summary of all repo knowledge."""
    lines = ["# FixPilot — Repo Knowledge Base\n"]
    lines.append(f"**Repos analyzed:** {len(profiles)}\n")

    # Summary table
    lines.append("| Repo | Language | Frameworks | Test Files | Scan Mode |")
    lines.append("|------|----------|------------|------------|-----------|")
    for p in profiles:
        name = p.get("name", "?")
        lang = p.get("tech_stack", {}).get("language", "?")
        fws = ", ".join(p.get("tech_stack", {}).get("frameworks", []))
        test_count = p.get("test_patterns", {}).get("test_files", 0)
        mode = p.get("scan_mode", "?")
        lines.append(f"| {name} | {lang} | {fws} | {test_count} | {mode} |")

    lines.append("")

    # Detail per repo
    for p in profiles:
        name = p.get("name", "?")
        lines.append(f"## {name}\n")
        lines.append(f"- **Language:** {p.get('tech_stack', {}).get('language', '?')}")
        lines.append(f"- **Frameworks:** {', '.join(p.get('tech_stack', {}).get('frameworks', [])) or 'none'}")
        lines.append(f"- **Test command:** `{p.get('test_command', 'not set')}`")
        lines.append(f"- **Build command:** `{p.get('build_command', 'not set')}`")
        lines.append(f"- **Entry points:** {', '.join(p.get('entry_points', [])[:5]) or 'none detected'}")
        lines.append(f"- **Error patterns:** {', '.join(p.get('error_patterns', [])) or 'none'}")
        lines.append(f"- **Top dirs:** {', '.join(p.get('structure', {}).get('top_dirs', [])[:8])}")
        lines.append(f"- **Config files:** {', '.join(p.get('structure', {}).get('config_files', []))}")
        lines.append("")

    return "\n".join(lines)


if __name__ == "__main__":
    main()
