"""Install and verify the framework through its own package contract."""
import json
from pathlib import Path
import subprocess
import tempfile

from .contract import validate_workspace
from .scaffold import legacy_shell_launcher, python_launcher, scaffold_package
from .sync import sync_workspace

PACKAGE_ID = "agent-tools"
DESCRIPTION = "使用 Agent Tools 创建、校验和同步技能与工具包，维护 knowledge/ 知识笔记。"
TOOLS = {
    "bootstrap": "生成、注册并自检 Agent Tools 工具包",
    "validate": "校验技能、工具包和知识笔记",
    "sync": "同步技能和命令的软链",
    "list": "列出资产、仓库路径和注册目录",
    "config": "查看或设置软链目标目录",
    "init-skill": "创建纯知识技能骨架",
    "init-package": "创建独立工具包骨架",
}

SKILL = f"""---
name: {PACKAGE_ID}
description: {json.dumps(DESCRIPTION, ensure_ascii=False)}
---

# Agent Tools

1. 先运行 `agent-tools --help` 和 `agent-tools <subcommand> --help` 确认参数。当前会话的 PATH 未包含注册目录时，直接调用该目录下的 `agent-tools`。
2. 用 `agent-tools list` 获取当前仓库根目录、注册位置及 Skills、Packages、Knowledge 清单。
3. 修改资产前阅读仓库根目录的 `AGENTS.md` 与 `docs/CONTRACT.md`，遵循当前仓库的维护约定。
4. 纯知识技能用 `init-skill` 创建。独立 CLI 用 `init-package` 创建，使用说明写在该工具包自己的 `SKILL.md`。
5. 业务和排障笔记在 `knowledge/` 下创建或更新 Markdown，按契约填写 YAML frontmatter。查找笔记时先用 `list` 定位，再读取仓库中的对应文件。
6. 完成修改后运行 `agent-tools validate` 和 `agent-tools sync`，检查校验和注册结果。
"""

LAUNCHER = python_launcher("""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from agent_tools.__main__ import main

sys.exit(main(sys.argv[1:], prog="agent-tools"))
""")

LEGACY_SKILL = SKILL.replace(
    "遵循当前仓库的维护约定。",
    "用 `git branch --show-current` 确认处于个人或团队分支。",
)

LEGACY_LAUNCHER = """#!/usr/bin/env python3
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from agent_tools.__main__ import main

sys.exit(main(prog="agent-tools"))
"""

SHELL_LAUNCHER = legacy_shell_launcher("""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(sys.argv[1]).resolve().parents[3]))

from agent_tools.__main__ import main

sys.exit(main(sys.argv[2:], prog="agent-tools"))
""")


def _run(command: list[str], cwd: Path) -> str:
    try:
        result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, timeout=15)
    except subprocess.TimeoutExpired as exc:
        raise ValueError(f"{' '.join(command)} timed out") from exc
    if result.returncode:
        raise ValueError(f"{' '.join(command)} failed: {result.stderr.strip() or result.stdout.strip()}")
    return result.stdout


def _create_package(package: Path):
    package.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=package.parent, prefix=".bootstrap-") as tmp:
        staging = Path(tmp)
        scaffold_package(staging, PACKAGE_ID, "Agent Tools", DESCRIPTION, [], ["Python"])
        draft = staging / "packages" / PACKAGE_ID
        manifest_path = draft / "toolpack.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["tools"] = [
            {"name": name, "description": description, "remote": False}
            for name, description in TOOLS.items()
        ]
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (draft / "SKILL.md").write_text(SKILL, encoding="utf-8")
        (draft / "bin" / PACKAGE_ID).write_text(LAUNCHER, encoding="utf-8")
        (draft / "scripts/main.py").unlink()
        (draft / "scripts").rmdir()
        draft.rename(package)


def _check_sync(result: dict):
    for item in result["skills"] + result["binaries"]:
        status = item["status"]
        if status.startswith("conflict_") or (
            (item.get("name") == PACKAGE_ID or item.get("command") == PACKAGE_ID)
            and status.startswith("skipped_external_symlink:")
        ):
            raise ValueError(f"Cannot register {item['target']}: {status}")


def bootstrap_workspace(root: Path) -> dict:
    repo = Path(_run(["git", "rev-parse", "--show-toplevel"], root).strip()).resolve()
    if repo != root:
        raise ValueError(f"Bootstrap requires the repository root: {repo}")
    branch = _run(["git", "branch", "--show-current"], root).strip()

    package = root / "packages" / PACKAGE_ID
    if (root / "skills" / PACKAGE_ID).exists():
        raise ValueError(f"Package ID conflicts with {root / 'skills' / PACKAGE_ID}")
    created = not (package.exists() or package.is_symlink())
    if created:
        _create_package(package)
    launcher = package / "bin" / PACKAGE_ID
    skill = package / "SKILL.md"
    if not created and not package.is_symlink():
        migrations = (
            (launcher, (LEGACY_LAUNCHER, SHELL_LAUNCHER), LAUNCHER),
            (skill, (LEGACY_SKILL,), SKILL),
        )
        for path, old_versions, new in migrations:
            if path.is_file() and not path.is_symlink() and path.read_text(encoding="utf-8") in old_versions:
                path.write_text(new, encoding="utf-8", newline="\n")
    for directory in ("skills", "knowledge"):
        (root / directory).mkdir(exist_ok=True)

    validation = validate_workspace(root)
    if not validation["ok"]:
        raise ValueError("Workspace validation failed:\n" + "\n".join(validation["errors"]))
    preview = sync_workspace(root, check_only=True)
    _check_sync(preview)
    if not any(item["command"] == PACKAGE_ID and Path(item["source"]) == launcher
               for item in preview["binaries"]):
        raise ValueError(f"{package} must register {launcher} as {PACKAGE_ID}")
    result = sync_workspace(root)
    _check_sync(result)

    executable = Path(next(
        item["target"] for item in result["binaries"] if item["command"] == PACKAGE_ID
    )).absolute()
    for name in TOOLS:
        _run([str(executable), name, "--help"], root.parent)
    inventory = json.loads(_run([str(executable), "list"], root.parent))
    if inventory["root"] != str(root) or PACKAGE_ID not in inventory["packages"]:
        raise ValueError(f"{executable} did not discover its package in {root}")

    skill_paths = [(Path(directory) / PACKAGE_ID / "SKILL.md").absolute() for directory in result["skill_dirs"]]
    if any(path.resolve() != (package / "SKILL.md").resolve() or not path.is_file() for path in skill_paths):
        raise ValueError("Registered Agent Tools skill did not resolve to the generated package")
    return {
        "ok": True,
        "root": str(root),
        "branch": branch,
        "created": created,
        "skills": [str(path) for path in skill_paths],
        "executable": str(executable),
        "verified_commands": list(TOOLS),
    }
