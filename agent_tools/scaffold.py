"""Create the standard skill and tool package skeletons."""
import json
from pathlib import Path
import shlex
import stat

from .contract import SLUG_RE


def legacy_shell_launcher(source: str) -> str:
    return """#!/bin/sh
python=python3
if ! "$python" -B -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    python="$HOME/.local/share/agent-tools/bin/python3.12"
    if [ ! -x "$python" ]; then
        printf '%s\n' 'Agent Tools requires Python 3.10+. Run sh agent_tools/install.sh from your workspace.' >&2
        exit 1
    fi
fi
""" + f'exec "$python" -B -c {shlex.quote(source)} "$0" "$@"\n'


def python_launcher(source: str) -> str:
    return """#!/bin/sh
''':'
python=python3
if ! "$python" -B -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
    python="$HOME/.local/share/agent-tools/bin/python3.12"
    if [ ! -x "$python" ]; then
        printf '%s\n' 'Agent Tools requires Python 3.10+. Run the Agent Tools installer from your workspace.' >&2
        exit 1
    fi
fi
exec "$python" -B "$0" "$@"
':'''
from pathlib import Path
import os
import sys

def execute(python, script, args):
    command = [str(python), "-B", str(script), *args]
    if os.name == "nt":
        import subprocess
        raise SystemExit(subprocess.run(command).returncode)
    os.execv(str(python), command)

if sys.version_info < (3, 10):
    python = Path.home() / ".local/share/agent-tools/bin/python3.12"
    if os.name == "nt":
        python = Path(str(python) + ".exe")
    if not python.is_file():
        raise SystemExit("Agent Tools requires Python 3.10+. Run the Agent Tools installer from your workspace.")
    execute(python, Path(__file__).resolve(), sys.argv[1:])
""" + source


def scaffold_skill(root: Path, skill_id: str, description: str, business_lines: list[str], tech_stacks: list[str]):
    if not SLUG_RE.match(skill_id):
        raise ValueError(f"Invalid skill id '{skill_id}'; use lowercase letters, digits, and hyphens")
    target = root / "skills" / skill_id
    if target.exists() or (root / "packages" / skill_id).exists():
        raise ValueError(f"'{skill_id}' already exists in skills/ or packages/")
    target.mkdir(parents=True)
    md = "\n".join([
        "---",
        f"name: {skill_id}",
        f"description: {json.dumps(description, ensure_ascii=False)}",
        "metadata:",
        f"  business_lines: {json.dumps(business_lines, ensure_ascii=False)}",
        f"  tech_stacks: {json.dumps(tech_stacks, ensure_ascii=False)}",
        "  match_keywords: []",
        "---",
        "",
        f"# {skill_id}",
        "",
        description,
        "",
    ])
    (target / "SKILL.md").write_text(md, encoding="utf-8")
    return {"created": str(target / "SKILL.md")}


def scaffold_package(root: Path, pkg_id: str, title: str, description: str, business_lines: list[str], tech_stacks: list[str]):
    if not SLUG_RE.match(pkg_id):
        raise ValueError(f"Invalid package id '{pkg_id}'; use lowercase letters, digits, and hyphens")
    target = root / "packages" / pkg_id
    if target.exists() or (root / "skills" / pkg_id).exists():
        raise ValueError(f"'{pkg_id}' already exists in packages/ or skills/")
    (target / "bin").mkdir(parents=True)
    (target / "scripts").mkdir(parents=True)

    (target / "scripts/main.py").write_text(
        '#!/usr/bin/env python3\nimport argparse\nimport json\n\n'
        f'p = argparse.ArgumentParser(prog={pkg_id!r}, description={description!r})\n'
        'sub = p.add_subparsers(dest="subcommand", required=True)\n'
        'sub.add_parser("ping", help="Health check")\n'
        'args = p.parse_args()\n'
        'print(json.dumps({"ok": True, "subcommand": args.subcommand}, ensure_ascii=False, indent=2))\n',
        encoding="utf-8",
    )
    bin_file = target / "bin" / pkg_id
    bin_file.write_text(python_launcher("""
from pathlib import Path
import os
import sys

script = Path(__file__).resolve().parents[1] / "scripts/main.py"
execute(sys.executable, script, sys.argv[1:])
"""), encoding="utf-8")
    bin_file.chmod(bin_file.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    manifest = {
        "id": pkg_id,
        "title": title,
        "description": description,
        "business_lines": business_lines,
        "tech_stacks": tech_stacks,
        "cli": {"command": pkg_id, "bin": f"bin/{pkg_id}", "help": f"{pkg_id} --help"},
        "tools": [{"name": "ping", "description": "健康检查示例子命令", "remote": False}],
    }
    (target / "toolpack.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    skill_md = "\n".join([
        "---",
        f"name: {pkg_id}",
        f"description: {json.dumps(f'{title}：{description}', ensure_ascii=False)}",
        "metadata:",
        f"  business_lines: {json.dumps(business_lines, ensure_ascii=False)}",
        f"  tech_stacks: {json.dumps(tech_stacks, ensure_ascii=False)}",
        "---",
        "",
        f"# {title} (`{pkg_id}`)",
        "",
        description,
        "",
        "## 参数确认与调用约定",
        "",
        "调用前必须先运行 `--help` 核实子命令与精确参数，禁止猜测参数名：",
        "",
        "```sh",
        f"{pkg_id} --help",
        f"{pkg_id} <subcommand> --help",
        "```",
        "",
    ])
    (target / "SKILL.md").write_text(skill_md, encoding="utf-8")
    return {"created_package": str(target), "files": ["toolpack.json", "SKILL.md", f"bin/{pkg_id}", "scripts/main.py"]}
