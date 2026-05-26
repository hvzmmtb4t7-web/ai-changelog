#!/usr/bin/env python3
"""
ai-changelog: Generate beautiful changelogs from git history using AI.

Reads your git log, understands the changes, and produces structured
CHANGELOG entries with semantic versioning awareness.

Zero dependencies — only Python 3.7+ stdlib.
"""

__version__ = "1.0.0"

import argparse
import json
import os
import re
import subprocess
import sys
import textwrap
import urllib.request
import urllib.error
from datetime import datetime

# ── Config ──────────────────────────────────────────────────────────────────

CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".ai-changelog")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

DEFAULT_CONFIG = {
    "api_key": "",
    "base_url": "https://api.deepseek.com/v1",
    "model": "deepseek-chat",
    "language": "en",
    "max_commits": 50,
    "group_by": "type",
}

PROVIDERS = {
    "deepseek": {
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "env_key": "DEEPSEEK_API_KEY",
    },
    "openai": {
        "name": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-4o-mini",
        "env_key": "OPENAI_API_KEY",
    },
    "ollama": {
        "name": "Ollama (local)",
        "base_url": "http://localhost:11434/v1",
        "model": "llama3",
        "env_key": "",
    },
}

# ── System Prompts ──────────────────────────────────────────────────────────

SYSTEM_PROMPT_EN = """You are a changelog generator. Given a list of git commits, produce a structured changelog.

Rules:
- Group changes by type: Features, Bug Fixes, Performance, Refactoring, Documentation, Other
- Use markdown format
- Each entry: concise description (one line)
- Remove commit hashes and author info from entries
- Merge related commits into single entries when possible
- Skip trivial commits (version bumps, merge commits, CI-only changes)
- Add a brief summary at the top if there are many changes
- Output ONLY the changelog content, no wrapper text"""

SYSTEM_PROMPT_ZH = """你是一个变更日志生成器。根据 git 提交记录生成结构化的变更日志。

规则：
- 按类型分组：新功能、问题修复、性能优化、代码重构、文档更新、其他
- 使用 markdown 格式
- 每条记录：简洁描述（一行）
- 去掉 commit hash 和作者信息
- 相关的 commit 合并为一条记录
- 跳过琐碎的提交（版本号变更、合并提交、CI 配置）
- 如果改动很多，在顶部加一段简要总结
- 只输出变更日志内容，不要输出其他文本"""

VERSION_PROMPT_EN = """You are a semantic versioning expert. Given a list of commits, determine the next version number.

Rules:
- Follow Semantic Versioning (semver.org): MAJOR.MINOR.PATCH
- MAJOR: breaking changes (BREAKING CHANGE, ! suffix, or incompatible API changes)
- MINOR: new features (feat:)
- PATCH: bug fixes (fix:), docs, chores, refactoring
- If no version exists yet, suggest 1.0.0
- Output ONLY the version number (e.g., 1.2.3), nothing else"""

VERSION_PROMPT_ZH = """你是语义化版本号专家。根据提交记录确定下一个版本号。

规则：
- 遵循语义化版本 (semver.org)：MAJOR.MINOR.PATCH
- MAJOR：破坏性变更（BREAKING CHANGE、! 后缀、不兼容的 API 变更）
- MINOR：新功能（feat:）
- PATCH：修复（fix:）、文档、杂项、重构
- 如果还没有版本，建议 1.0.0
- 只输出版本号（如 1.2.3），不要输出其他内容"""

# ── Git Helpers ─────────────────────────────────────────────────────────────

def run_git(args: list, check: bool = True) -> str:
    """Run a git command and return stdout."""
    try:
        r = subprocess.run(
            ["git"] + args,
            capture_output=True, text=True,
            check=check,
        )
        return r.stdout.strip()
    except subprocess.CalledProcessError as e:
        return e.stderr.strip()
    except FileNotFoundError:
        print("Error: git is not installed or not in PATH.", file=sys.stderr)
        sys.exit(1)


def is_git_repo() -> bool:
    try:
        subprocess.run(
            ["git", "rev-parse", "--git-dir"],
            capture_output=True, check=True,
        )
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False


def get_tags() -> list:
    """Get all tags sorted by version."""
    raw = run_git(["tag", "--sort=-v:refname"], check=False)
    if not raw:
        return []
    return raw.split("\n")


def get_latest_tag() -> str:
    """Get the latest tag, or empty string if none."""
    tags = get_tags()
    return tags[0] if tags else ""


def get_commits_since(since_ref: str = "", max_count: int = 50) -> list:
    """Get commits since a ref (tag or hash). Returns list of dicts."""
    fmt = "%H|%h|%s|%an|%ai"
    if since_ref:
        cmd = ["log", f"{since_ref}..HEAD", f"--pretty=format:{fmt}", f"-{max_count}"]
    else:
        cmd = ["log", f"--pretty=format:{fmt}", f"-{max_count}"]

    raw = run_git(cmd, check=False)
    if not raw:
        return []

    commits = []
    for line in raw.split("\n"):
        parts = line.split("|", 4)
        if len(parts) == 5:
            commits.append({
                "hash": parts[0],
                "short_hash": parts[1],
                "subject": parts[2],
                "author": parts[3],
                "date": parts[4],
            })
    return commits


def get_commit_stats(since_ref: str = "") -> str:
    """Get diff stat summary since a ref."""
    if since_ref:
        return run_git(["diff", "--stat", f"{since_ref}..HEAD"], check=False)
    return run_git(["diff", "--stat", "HEAD~10..HEAD"], check=False)


def get_repo_name() -> str:
    """Get repository name from remote URL."""
    remote = run_git(["remote", "get-url", "origin"], check=False)
    if remote:
        # Extract repo name from URL
        match = re.search(r"[:/]([^/]+/[^/.]+?)(?:\.git)?$", remote)
        if match:
            return match.group(1)
    # Fallback to directory name
    return os.path.basename(os.getcwd())


def get_latest_version_from_changelog(changelog_path: str) -> str:
    """Extract the latest version from existing CHANGELOG.md."""
    if not os.path.exists(changelog_path):
        return ""
    try:
        with open(changelog_path, "r", encoding="utf-8") as f:
            content = f.read()
        # Find version patterns like ## [1.2.3] or ## 1.2.3
        matches = re.findall(r"##\s*\[?v?(\d+\.\d+\.\d+)\]?", content)
        if matches:
            return matches[0]
    except IOError:
        pass
    return ""


def conventional_type(subject: str) -> str:
    """Extract conventional commit type from subject."""
    match = re.match(r"^(\w+)(?:\(.+?\))?!?:\s", subject)
    if match:
        return match.group(1).lower()
    return "other"


def is_trivial(subject: str) -> bool:
    """Check if a commit is trivial (should be skipped)."""
    trivial_patterns = [
        r"^Merge\s",
        r"^merge\s",
        r"^v?\d+\.\d+\.\d+$",
        r"^bump\s",
        r"^chore\(release\)",
        r"^ci:",
        r"^build\(deps\)",
        r"^Merge pull request",
    ]
    for pat in trivial_patterns:
        if re.match(pat, subject, re.IGNORECASE):
            return True
    return False


# ── Config Helpers ──────────────────────────────────────────────────────────

def load_config() -> dict:
    """Load config from file and env vars."""
    config = dict(DEFAULT_CONFIG)

    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                config.update(saved)
        except (json.JSONDecodeError, IOError):
            pass

    env_map = {
        "AI_CHANGELOG_API_KEY": "api_key",
        "AI_CHANGELOG_BASE_URL": "base_url",
        "AI_CHANGELOG_MODEL": "model",
        "AI_CHANGELOG_LANGUAGE": "language",
        "OPENAI_API_KEY": "api_key",
        "DEEPSEEK_API_KEY": "api_key",
    }
    for env_name, config_key in env_map.items():
        val = os.environ.get(env_name, "").strip()
        if val and (config_key != "api_key" or not config.get("api_key")):
            config[config_key] = val

    return config


def save_config(config: dict):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    print(f"Config saved to {CONFIG_FILE}")


def interactive_init():
    print("\n  ai-changelog setup\n")

    print("  Choose your AI provider:")
    for i, (key, info) in enumerate(PROVIDERS.items(), 1):
        print(f"    {i}. {info['name']}")
    print()

    choice = input("  Enter number [1]: ").strip() or "1"
    provider_keys = list(PROVIDERS.keys())

    try:
        idx = int(choice) - 1
        provider = provider_keys[idx]
    except (ValueError, IndexError):
        provider = "deepseek"

    prov = PROVIDERS[provider]
    config = load_config()
    config["base_url"] = prov["base_url"]
    config["model"] = prov["model"]

    if provider == "ollama":
        print(f"\n  Using Ollama at {prov['base_url']}")
    else:
        env_key = prov["env_key"]
        env_val = os.environ.get(env_key, "")
        if env_val:
            print(f"\n  Found {env_key} in environment.")
            config["api_key"] = env_val
        else:
            key = input(f"  Enter {prov['name']} API key: ").strip()
            if key:
                config["api_key"] = key

    lang = input("  Changelog language (en/zh) [en]: ").strip() or "en"
    config["language"] = lang

    save_config(config)
    print("\n  Setup complete! Usage:\n")
    print("    python ai_changelog.py              # Generate changelog")
    print("    python ai_changelog.py --version    # Auto-detect next version")
    print("    python ai_changelog.py --release    # Generate + create GitHub release\n")


# ── AI API ──────────────────────────────────────────────────────────────────

def call_ai(system_prompt: str, user_prompt: str, config: dict) -> str:
    """Call OpenAI-compatible chat API."""
    url = config["base_url"].rstrip("/") + "/chat/completions"

    payload = {
        "model": config["model"],
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.3,
        "max_tokens": 2000,
    }

    headers = {
        "Content-Type": "application/json",
        "User-Agent": f"ai-changelog/{__version__}",
    }
    if config.get("api_key"):
        headers["Authorization"] = f"Bearer {config['api_key']}"

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")

    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return body["choices"][0]["message"]["content"].strip()
    except urllib.error.HTTPError as e:
        error_body = e.read().decode("utf-8", errors="replace")[:500]
        print(f"\n  API Error ({e.code}): {error_body}", file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"\n  Connection Error: {e.reason}", file=sys.stderr)
        sys.exit(1)
    except (KeyError, IndexError, json.JSONDecodeError) as e:
        print(f"\n  Parse Error: {e}", file=sys.stderr)
        sys.exit(1)


def suggest_version(commits: list, config: dict, current_version: str = "") -> str:
    """Use AI to suggest next semantic version."""
    commit_list = "\n".join(f"- {c['subject']}" for c in commits[:30])

    prompt = f"Current version: {current_version or 'none (initial release)'}\n\nCommits:\n{commit_list}"

    lang = config.get("language", "en")
    system = VERSION_PROMPT_ZH if lang == "zh" else VERSION_PROMPT_EN

    result = call_ai(system, prompt, config)
    # Extract version number from response
    match = re.search(r"(\d+\.\d+\.\d+)", result)
    return match.group(1) if match else "1.0.0"


def generate_changelog(commits: list, config: dict) -> str:
    """Generate changelog content from commits."""
    # Filter out trivial commits
    significant = [c for c in commits if not is_trivial(c["subject"])]
    if not significant:
        return "No significant changes."

    commit_list = "\n".join(
        f"- {c['subject']} ({c['short_hash']})"
        for c in significant
    )

    lang = config.get("language", "en")
    system = SYSTEM_PROMPT_ZH if lang == "zh" else SYSTEM_PROMPT_EN

    return call_ai(system, commit_list, config)


# ── Output Formatters ───────────────────────────────────────────────────────

def format_markdown(version: str, date: str, changelog: str, repo: str = "") -> str:
    """Format as markdown changelog entry."""
    header = f"## [{version}]" if version else "## [Unreleased]"
    if repo and version:
        header += f"(https://github.com/{repo}/releases/tag/v{version})"
    header += f" — {date}"

    return f"{header}\n\n{changelog}\n"


def format_full_changelog(new_entry: str, existing: str = "") -> str:
    """Merge new entry into existing changelog."""
    title = "# Changelog\n\nAll notable changes to this project will be documented in this file.\n"

    if existing:
        # Find where to insert (after title, before first version)
        lines = existing.split("\n")
        insert_idx = 0
        for i, line in enumerate(lines):
            if line.startswith("## ["):
                insert_idx = i
                break
        if insert_idx > 0:
            before = "\n".join(lines[:insert_idx])
            after = "\n".join(lines[insert_idx:])
            return f"{before}\n\n{new_entry}\n{after}"
        return f"{existing}\n\n{new_entry}\n"

    return f"{title}\n{new_entry}\n"


def generate_github_release_notes(version: str, changelog: str, repo: str) -> str:
    """Format for GitHub Release."""
    return f"## What's Changed\n\n{changelog}\n\n**Full Changelog**: https://github.com/{repo}/compare/v{get_latest_tag()}...v{version}"


# ── CLI ─────────────────────────────────────────────────────────────────────

def print_banner():
    print(f"\n  ai-changelog v{__version__} — AI-powered changelogs\n")


def main():
    parser = argparse.ArgumentParser(
        description="Generate beautiful changelogs from git history using AI.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Examples:
              %(prog)s                        Generate changelog since last tag
              %(prog)s --since v1.0.0         Generate changelog since v1.0.0
              %(prog)s --version              Auto-detect next version + changelog
              %(prog)s --release              Generate + create GitHub release
              %(prog)s --output CHANGELOG.md  Write to file
              %(prog)s init                   Interactive setup

            Environment Variables:
              AI_CHANGELOG_API_KEY   API key (also accepts OPENAI_API_KEY, DEEPSEEK_API_KEY)
              AI_CHANGELOG_BASE_URL  API base URL
              AI_CHANGELOG_MODEL     Model name
              AI_CHANGELOG_LANGUAGE  Output language (en/zh)
        """),
    )

    parser.add_argument("command", nargs="?", choices=["init"],
                        help="Subcommand: init (setup)")
    parser.add_argument("--since", metavar="REF",
                        help="Generate changelog since this tag/commit (default: last tag)")
    parser.add_argument("--all", action="store_true",
                        help="Generate changelog for all commits")
    parser.add_argument("--version", action="store_true",
                        help="Auto-detect and suggest next semantic version")
    parser.add_argument("--release", action="store_true",
                        help="Generate changelog and create GitHub release")
    parser.add_argument("--output", "-o", metavar="FILE",
                        help="Write changelog to file (default: stdout)")
    parser.add_argument("--max-commits", type=int, default=0,
                        help="Max commits to analyze (default: from config)")
    parser.add_argument("-k", "--api-key", help="Override API key")
    parser.add_argument("-u", "--base-url", help="Override API base URL")
    parser.add_argument("-m", "--model", help="Override model name")
    parser.add_argument("-l", "--language", choices=["en", "zh"],
                        help="Output language")
    parser.add_argument("-p", "--provider", choices=list(PROVIDERS.keys()),
                        help="Use a preset provider")
    parser.add_argument("--dry-run", action="store_true",
                        help="Preview without creating release")
    parser.add_argument("--tool-version", action="version",
                        version=f"%(prog)s {__version__}")

    args = parser.parse_args()

    # Handle init
    if args.command == "init":
        interactive_init()
        return

    # Check git repo
    if not is_git_repo():
        print("Error: Not a git repository.", file=sys.stderr)
        sys.exit(1)

    # Load config
    config = load_config()

    # Apply CLI overrides
    if args.provider:
        prov = PROVIDERS[args.provider]
        config["base_url"] = prov["base_url"]
        config["model"] = prov["model"]
        if not config.get("api_key") and prov.get("env_key"):
            config["api_key"] = os.environ.get(prov["env_key"], "")

    if args.api_key:
        config["api_key"] = args.api_key
    if args.base_url:
        config["base_url"] = args.base_url
    if args.model:
        config["model"] = args.model
    if args.language:
        config["language"] = args.language
    if args.max_commits:
        config["max_commits"] = args.max_commits

    # Check API key
    if not config.get("api_key") and "localhost" not in config.get("base_url", ""):
        if "11434" not in config.get("base_url", ""):
            print("Error: No API key. Run `ai_changelog.py init` or set AI_CHANGELOG_API_KEY.",
                  file=sys.stderr)
            sys.exit(1)

    print_banner()

    # Determine range
    since_ref = args.since
    if not since_ref and not args.all:
        since_ref = get_latest_tag()
        if since_ref:
            print(f"  Since: {since_ref}")
        else:
            print("  No tags found. Generating for recent commits.")

    # Get commits
    max_count = config.get("max_commits", 50)
    commits = get_commits_since(since_ref, max_count)

    if not commits:
        print("  No commits found in range.")
        sys.exit(0)

    print(f"  Commits: {len(commits)}")

    # Get current version
    current = get_latest_tag().lstrip("v") if get_latest_tag() else ""
    repo = get_repo_name()
    date = datetime.now().strftime("%Y-%m-%d")

    # Generate version if requested
    version = ""
    if args.version or args.release:
        print("  Analyzing version bump...")
        version = suggest_version(commits, config, current)
        print(f"  Suggested version: v{version}")
    elif current:
        version = current

    # Generate changelog
    print("  Generating changelog...")
    changelog = generate_changelog(commits, config)

    # Format output
    entry = format_markdown(version, date, changelog, repo)

    # Write or print
    if args.output:
        # Merge with existing if file exists
        existing = ""
        if os.path.exists(args.output):
            with open(args.output, "r", encoding="utf-8") as f:
                existing = f.read()

        full = format_full_changelog(entry, existing)
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(full)
        print(f"\n  Written to {args.output}")
    else:
        print()
        print("  ────────────────────────────────────────")
        for line in entry.split("\n"):
            print(f"  {line}")
        print("  ────────────────────────────────────────")

    # GitHub Release
    if args.release and version:
        tag = f"v{version}"
        print(f"\n  Creating GitHub release {tag}...")

        if args.dry_run:
            print("  [dry-run] Would create release. Skipping.")
        else:
            release_notes = generate_github_release_notes(version, changelog, repo)
            # Write release notes to temp file for gh CLI
            tmp_file = os.path.join(CONFIG_DIR, "release_notes.md")
            os.makedirs(CONFIG_DIR, exist_ok=True)
            with open(tmp_file, "w", encoding="utf-8") as f:
                f.write(release_notes)

            # Create tag and release
            try:
                subprocess.run(["git", "tag", "-a", tag, "-m", f"Release {tag}"],
                               check=True, capture_output=True)
                subprocess.run(["git", "push", "origin", tag],
                               check=True, capture_output=True)
                subprocess.run(
                    ["gh", "release", "create", tag, "--title", tag,
                     "--notes-file", tmp_file],
                    check=True, capture_output=True,
                )
                print(f"  Release created: https://github.com/{repo}/releases/tag/{tag}")
            except subprocess.CalledProcessError as e:
                print(f"  Release creation failed: {e.stderr}", file=sys.stderr)
            except FileNotFoundError:
                print("  Error: 'gh' CLI not found. Install: https://cli.github.com/",
                      file=sys.stderr)

    print()


if __name__ == "__main__":
    main()
