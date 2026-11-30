"""CLI entrypoint: python3 -m agent_tools <validate|sync|list|init-skill|init-package|config>."""
import argparse
import json
from pathlib import Path
import stat
import sys

from .contract import SLUG_RE, discover_assets, validate_workspace
from .sync import DEFAULT_CONFIG_PATH, resolve_targets, save_user_config, sync_workspace

DEFAULT_ROOT = Path(__file__).resolve().parents[1]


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
    bin_file.write_text(
        '#!/usr/bin/env python3\nfrom pathlib import Path\nimport os\nimport sys\n\n'
        'SCRIPT = Path(__file__).resolve().parents[1] / "scripts/main.py"\n'
        'os.execv(sys.executable, [sys.executable, "-B", str(SCRIPT), *sys.argv[1:]])\n',
        encoding="utf-8",
    )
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


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m agent_tools", description="Agent Tools 框架 CLI")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="仓库根目录")
    sub = parser.add_subparsers(dest="command", required=True)

    val = sub.add_parser("validate", help="按框架契约校验 skills/、packages/、knowledge/")
    val.add_argument("--skip-cli-help", action="store_true", help="跳过 CLI --help 子进程自检")

    sync = sub.add_parser("sync", help="自动发现并同步软链（默认仅 ~/.agents/skills 与 ~/.local/bin）")
    sync.add_argument("--check", action="store_true", help="只检查不修改磁盘")
    sync.add_argument("--skill-dir", action="append", dest="skill_dirs", help="覆盖本次软链的目标技能目录（可多次指定）")
    sync.add_argument("--bin-dir", help="覆盖本次软链的目标可执行目录")

    sub.add_parser("list", help="列出当前工作区中的 skills、packages、knowledge 与目标软链目录")

    cfg = sub.add_parser("config", help="查看或设置用户自定义的软链目标目录（~/.config/agent-tools/config.json）")
    cfg.add_argument("--config-file", type=Path, default=DEFAULT_CONFIG_PATH)
    cfg.add_argument("--skill-dirs", help="逗号分隔的技能软链目录列表，例如 ~/.agents/skills,~/.claude/skills")
    cfg.add_argument("--bin-dir", help="CLI 软链目录，默认 ~/.local/bin")

    init_s = sub.add_parser("init-skill", help="按契约生成新知识技能骨架 skills/<id>/SKILL.md")
    init_s.add_argument("id")
    init_s.add_argument("--description", required=True)
    init_s.add_argument("--business-lines", default="")
    init_s.add_argument("--tech-stacks", default="")

    init_p = sub.add_parser("init-package", help="按契约生成新独立工具包骨架 packages/<id>/{toolpack.json,SKILL.md,bin/<id>}")
    init_p.add_argument("id")
    init_p.add_argument("--title", required=True)
    init_p.add_argument("--description", required=True)
    init_p.add_argument("--business-lines", default="")
    init_p.add_argument("--tech-stacks", default="")

    args = parser.parse_args(argv)
    root = args.root.resolve()
    split_csv = lambda s: [x.strip() for x in s.split(",") if x.strip()]

    try:
        if args.command == "validate":
            res = validate_workspace(root, run_cli_help=not args.skip_cli_help)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0 if res["ok"] else 1
        if args.command == "sync":
            check = validate_workspace(root, run_cli_help=False)
            if not check["ok"]:
                print(json.dumps(check, ensure_ascii=False, indent=2), file=sys.stderr)
                return 1
            res = sync_workspace(root, skill_dirs=args.skill_dirs, bin_dir=args.bin_dir, check_only=args.check)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            has_conflict = any(
                item["status"].startswith("conflict_")
                for group in (res["skills"], res["binaries"]) for item in group
            )
            return 1 if has_conflict else 0
        if args.command == "list":
            assets = discover_assets(root)
            sdirs, bdir = resolve_targets(root)
            print(json.dumps({
                "root": str(root),
                "target_skill_dirs": [str(p) for p in sdirs],
                "target_bin_dir": str(bdir),
                "skills": [p.name for p in assets["skills"]],
                "packages": [p.name for p in assets["packages"]],
                "knowledge": [str(p.relative_to(root / "knowledge")) for p in assets["knowledge"]],
            }, ensure_ascii=False, indent=2))
            return 0
        if args.command == "config":
            if args.skill_dirs is None and args.bin_dir is None:
                sdirs, bdir = resolve_targets(root, config_path=args.config_file)
                print(json.dumps({"config_file": str(args.config_file), "skill_dirs": [str(p) for p in sdirs], "bin_dir": str(bdir)}, ensure_ascii=False, indent=2))
                return 0
            sdirs = split_csv(args.skill_dirs) if args.skill_dirs is not None else None
            print(json.dumps(save_user_config(args.config_file, skill_dirs=sdirs, bin_dir=args.bin_dir), ensure_ascii=False, indent=2))
            return 0
        if args.command == "init-skill":
            print(json.dumps(scaffold_skill(root, args.id, args.description, split_csv(args.business_lines), split_csv(args.tech_stacks)), ensure_ascii=False, indent=2))
            return 0
        if args.command == "init-package":
            print(json.dumps(scaffold_package(root, args.id, args.title, args.description, split_csv(args.business_lines), split_csv(args.tech_stacks)), ensure_ascii=False, indent=2))
            return 0
    except (OSError, ValueError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
