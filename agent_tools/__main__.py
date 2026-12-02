"""Command-line entry point for Agent Tools."""
import argparse
import json
from pathlib import Path
import sys

from .bootstrap import bootstrap_workspace
from .contract import discover_assets, run_package_tests, validate_workspace
from .scaffold import scaffold_package, scaffold_skill
from .sync import DEFAULT_CONFIG_PATH, resolve_targets, save_user_config, sync_workspace

DEFAULT_ROOT = Path(__file__).resolve().parents[1]


def main(argv=None, *, prog="python3 -m agent_tools"):
    parser = argparse.ArgumentParser(prog=prog, description="Agent Tools 框架 CLI")
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT, help="仓库根目录")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("bootstrap", help="在当前工作区创建、同步并自检 Agent Tools 工具包")

    val = sub.add_parser("validate", help="按框架契约校验 skills/、packages/、knowledge/（支持指定单个或多个目标）")
    val.add_argument("targets", nargs="*", help="可选：仅校验指定的资产 ID 或相对路径（如 my-skill、packages/my-tool）")
    val.add_argument("--skip-cli-help", action="store_true", help="跳过 CLI 及子命令 --help 软链自检")

    tst = sub.add_parser("test", help="运行独立工具包自带的单测套件（packages/<id>/tests 或 toolpack.json test 声明）")
    tst.add_argument("targets", nargs="*", help="可选：仅运行指定工具包 ID 的测试")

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
        if args.command == "bootstrap":
            print(json.dumps(bootstrap_workspace(root), ensure_ascii=False, indent=2))
            return 0
        if args.command == "validate":
            res = validate_workspace(root, run_cli_help=not args.skip_cli_help, targets=args.targets or None)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0 if res["ok"] else 1
        if args.command == "test":
            res = run_package_tests(root, targets=args.targets or None)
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
