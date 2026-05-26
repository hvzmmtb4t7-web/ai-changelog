# ai-changelog

> Generate beautiful changelogs from git history using AI.

**用 AI 从 git 历史自动生成结构化的变更日志。**

Reads your git log, understands the changes, and produces structured CHANGELOG entries with semantic versioning awareness. Supports DeepSeek, GPT, Claude, Ollama, and more.

读取 git 日志，理解代码变更，生成结构化的 CHANGELOG，自动推断语义化版本号。支持 DeepSeek、GPT、Claude、Ollama 等。

---

## Features / 功能

- **Zero dependencies** — only Python 3.7+ stdlib, no pip install needed
- **零依赖** — 只需 Python 3.7+ 标准库，无需 pip install
- **AI-powered** — understands commit intent, merges related changes
- **AI 驱动** — 理解提交意图，自动合并相关变更
- **Semantic versioning** — auto-detects version bump (major/minor/patch)
- **语义化版本** — 自动推断版本号升级类型
- **GitHub Release** — one command to generate + create a release
- **GitHub Release** — 一条命令生成 + 创建发布
- **Multi-format** — markdown, stdout, or merge into existing CHANGELOG
- **多格式** — markdown、标准输出，或合并到已有 CHANGELOG
- **Multi-provider** — DeepSeek (default), OpenAI, Claude, Ollama
- **多模型** — DeepSeek（默认）、OpenAI、Claude、Ollama

## Install / 安装

```bash
git clone https://github.com/hvzmmtb4t7-web/ai-changelog.git
cd ai-changelog

# Copy to PATH / 复制到 PATH
cp ai_changelog.py /usr/local/bin/ai-changelog    # Linux/Mac
# or / 或者直接用 python
python ai_changelog.py init
```

**Zero dependencies** — just Python 3.7+ stdlib.

**零依赖** — 只需 Python 3.7+ 标准库。

## Quick Start / 快速开始

```bash
# 1. Setup / 配置
python ai_changelog.py init

# 2. Generate changelog since last tag / 从最近的 tag 生成变更日志
python ai_changelog.py

# 3. Auto-detect next version / 自动推断下一个版本号
python ai_changelog.py --version

# 4. Write to file / 写入文件
python ai_changelog.py --output CHANGELOG.md
```

## Usage / 用法

```bash
# Generate since last tag (default) / 从最近 tag 生成（默认）
python ai_changelog.py

# Generate since specific tag / 从指定 tag 生成
python ai_changelog.py --since v1.0.0

# Generate for all commits / 生成所有提交的变更日志
python ai_changelog.py --all

# Auto-detect next version + changelog / 自动推断版本号 + 生成日志
python ai_changelog.py --version

# Generate + create GitHub release / 生成 + 创建 GitHub Release
python ai_changelog.py --release

# Write to file (merges with existing) / 写入文件（自动合并已有内容）
python ai_changelog.py --output CHANGELOG.md

# Use preset provider / 使用预设模型
python ai_changelog.py -p openai

# Override model / 临时覆盖模型
python ai_changelog.py -k "sk-xxx" -m "gpt-4o"
```

## Output Example / 输出示例

```markdown
## [1.2.0] — 2026-05-26

### Features
- Add OAuth2 login support with Google and GitHub providers
- Implement dark mode toggle in settings

### Bug Fixes
- Fix memory leak in WebSocket connection handler
- Resolve race condition in concurrent file uploads

### Performance
- Optimize database queries reducing latency by 40%

### Refactoring
- Extract auth middleware into separate module
```

## Supported Providers / 支持的模型

| Provider | Default Model | Env Var |
|----------|--------------|---------|
| **DeepSeek** (default) | deepseek-chat | `DEEPSEEK_API_KEY` |
| **OpenAI** | gpt-4o-mini | `OPENAI_API_KEY` |
| **Claude** | claude-sonnet-4-20250514 | `ANTHROPIC_API_KEY` |
| **Ollama** (local) | llama3 | — |
| Any OpenAI-compatible | — | `AI_CHANGELOG_API_KEY` |

## Environment Variables / 环境变量

| Variable | Description / 说明 | Default / 默认值 |
|----------|-------------------|-----------------|
| `AI_CHANGELOG_API_KEY` | API key / API 密钥 | (required) |
| `AI_CHANGELOG_BASE_URL` | API base URL / API 地址 | `https://api.deepseek.com/v1` |
| `AI_CHANGELOG_MODEL` | Model name / 模型名称 | `deepseek-chat` |
| `AI_CHANGELOG_LANGUAGE` | Output language / 输出语言 | `en` |

## GitHub Release / 发布

```bash
# Generate changelog + create tag + publish release
# 生成变更日志 + 创建 tag + 发布 Release
python ai_changelog.py --release

# Preview without creating / 预览但不创建
python ai_changelog.py --release --dry-run
```

Requires [GitHub CLI](https://cli.github.com/) (`gh`) to be installed and authenticated.

需要安装并登录 [GitHub CLI](https://cli.github.com/) (`gh`)。

## Pair with ai-git-commit / 搭配 ai-git-commit

Use [ai-git-commit](https://github.com/hvzmmtb4t7-web/ai-git-commit) for better commit messages, then ai-changelog for better release notes.

用 [ai-git-commit](https://github.com/hvzmmtb4t7-web/ai-git-commit) 生成更好的 commit message，再用 ai-changelog 生成更好的发布日志。

```bash
# Good commits → Good changelogs
# 好的 commit → 好的 changelog
git add . && python ai_git_commit.py -y    # AI writes the commit
python ai_changelog.py --output CHANGELOG.md  # AI writes the changelog
```

## Why? / 为什么用这个？

| Problem | ai-changelog solution |
|---------|----------------------|
| Writing changelogs manually is tedious / 手写变更日志很痛苦 | AI reads git log and writes for you |
| "What changed since v1.0?" / "v1.0 以来改了什么？" | `--since v1.0.0` one command |
| Version number guessing / 版本号猜不准 | `--version` auto-detects semver |
| GitHub Release is manual / 手动创建 Release | `--release` one command |
| Related commits are scattered / 相关提交很分散 | AI merges them into one entry |

## License

MIT
