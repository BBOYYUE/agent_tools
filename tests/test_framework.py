import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from agent_tools.__main__ import main, scaffold_package, scaffold_skill
from agent_tools.bootstrap import LEGACY_SKILL, PREVIOUS_SKILL, SKILL, TOOLS, bootstrap_workspace
from agent_tools.contract import parse_frontmatter, run_package_tests, validate_workspace
from agent_tools.sync import save_user_config, sync_workspace

ROOT = Path(__file__).resolve().parents[1]


class FrameworkContractTests(unittest.TestCase):
    def test_bootstrap_from_fresh_clone_and_manage_assets_through_registered_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            upstream = base / "upstream"
            checkout = base / "checkout"
            home = base / "home"
            shutil.copytree(ROOT / "agent_tools", upstream / "agent_tools",
                            ignore=shutil.ignore_patterns("__pycache__"))
            home.mkdir()
            env = {**os.environ, "HOME": str(home), "AGENT_TOOLS_CONFIG": str(base / "unused-config.json")}

            def run(*args, cwd=base, check=True):
                return subprocess.run(args, cwd=cwd, env=env, capture_output=True,
                                      text=True, timeout=60, check=check)

            run("git", "init", "-b", "main", str(upstream))
            run("git", "add", "agent_tools", cwd=upstream)
            run("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "-m", "Framework", cwd=upstream)
            run("git", "clone", str(upstream), str(checkout))
            bootstrap = (sys.executable, "-B", "-m", "agent_tools", "bootstrap")
            binary = home / ".local/bin/agent-tools"
            binary.parent.mkdir(parents=True)
            foreign = base / "foreign-command"
            foreign.touch()
            binary.symlink_to(foreign)
            conflict = run(*bootstrap, cwd=checkout, check=False)
            self.assertEqual(conflict.returncode, 2, conflict.stderr)
            self.assertIn(str(binary), conflict.stderr)
            self.assertEqual(binary.resolve(), foreign.resolve())
            self.assertFalse((home / ".agents/skills/agent-tools").exists())
            binary.unlink()

            installed = json.loads(run("sh", "agent_tools/install.sh", cwd=checkout).stdout)
            self.assertTrue(installed["ok"])
            self.assertEqual(installed["branch"], "main")
            skill = home / ".agents/skills/agent-tools/SKILL.md"
            self.assertEqual(Path(installed["skills"][0]), skill)
            self.assertEqual(Path(installed["executable"]), binary)
            for old_skill in (LEGACY_SKILL, PREVIOUS_SKILL):
                skill.write_text(old_skill, encoding="utf-8")
                self.assertFalse(json.loads(run(*bootstrap, cwd=checkout).stdout)["created"])
                self.assertEqual(skill.read_text(encoding="utf-8"), SKILL)
            manifest_file = checkout / "packages/agent-tools/toolpack.json"
            stale_manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            stale_manifest["tools"] = [{"name": "list", "description": "stale", "remote": False}]
            manifest_file.write_text(json.dumps(stale_manifest) + "\n", encoding="utf-8")
            run(*bootstrap, cwd=checkout)
            refreshed_manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            self.assertEqual([t["name"] for t in refreshed_manifest["tools"]], list(TOOLS))

            run(str(binary), "init-skill", "test-guide", "--description", "Development conventions")
            run(str(binary), "init-package", "test-cli", "--title", "Test CLI", "--description", "Demo")
            (checkout / "knowledge/notes.md").write_text(
                '---\ntitle: Example\nbusiness_line: Example\ntech_stacks: []\n'
                'summary: Example notes\nstatus: draft\n---\n\nExample content.\n',
                encoding="utf-8",
            )
            self.assertTrue(json.loads(run(str(binary), "validate").stdout)["ok"])
            run(str(binary), "sync")
            inventory = json.loads(run(str(binary), "list").stdout)
            self.assertEqual(inventory["skills"], ["test-guide"])
            self.assertEqual(inventory["packages"], ["agent-tools", "test-cli"])
            self.assertEqual(inventory["knowledge"], ["notes.md"])
            self.assertTrue((home / ".agents/skills/test-guide/SKILL.md").is_file())
            ping = run(str(home / ".local/bin/test-cli"), "ping")
            self.assertTrue(json.loads(ping.stdout)["ok"])

            test_path = base / "test-path"
            test_path.mkdir()
            (test_path / "python3").write_text("#!/bin/sh\nexit 127\n")
            (test_path / "uv").write_text(
                '#!/bin/sh\nset -eu\nmkdir -p "$UV_PYTHON_BIN_DIR"\n'
                'ln -s "$AGENT_TOOLS_TEST_PYTHON" "$UV_PYTHON_BIN_DIR/python3.12"\n'
            )
            for name in ("python3", "uv"):
                (test_path / name).chmod(0o755)
            env["PATH"] = f"{test_path}{os.pathsep}{os.environ['PATH']}"
            env["AGENT_TOOLS_TEST_PYTHON"] = sys.executable
            run("git", "switch", "--detach", cwd=checkout)
            detached = json.loads(run("sh", "agent_tools/install.sh", cwd=checkout).stdout)
            self.assertTrue(detached["ok"])
            self.assertEqual(detached["branch"], "")
            self.assertTrue(json.loads(run(str(binary), "validate").stdout)["ok"])
            self.assertTrue(json.loads(run(str(home / ".local/bin/test-cli"), "ping").stdout)["ok"])
            self.assertFalse((checkout / ".venv").exists())

    def test_current_workspace_passes_contract_validation(self):
        result = validate_workspace(ROOT)
        self.assertTrue(result["ok"], result["errors"])

    def test_scaffold_validate_and_sync_default_consensus_dirs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "ws"
            home = base / "home"
            (ws / "skills").mkdir(parents=True)
            (ws / "packages").mkdir(parents=True)
            (ws / "knowledge").mkdir(parents=True)
            # Even if .claude / .codex exist on machine, default sync ONLY touches ~/.agents/skills
            (home / ".claude/skills").mkdir(parents=True)
            (home / ".codex/skills").mkdir(parents=True)

            scaffold_skill(ws, "demo-guide", "Demo guide description", ["安全"], ["Python"])
            scaffold_package(ws, "demo-cli", "Demo CLI", "Demo read-only tool", ["安全"], ["Python"])

            val = validate_workspace(ws)
            self.assertTrue(val["ok"], val["errors"])
            self.assertEqual(val["counts"], {"skills": 1, "packages": 1, "knowledge": 0})

            synced = sync_workspace(ws, home=home)
            self.assertEqual(synced["skill_dirs"], [str(home / ".agents/skills")])
            self.assertEqual(synced["bin_dir"], str(home / ".local/bin"))
            self.assertEqual(
                sorted(p.name for p in (home / ".agents/skills").iterdir()),
                ["demo-cli", "demo-guide"],
            )
            self.assertEqual(list((home / ".claude/skills").iterdir()), [])
            self.assertTrue((home / ".local/bin/demo-cli").is_symlink())

            # Custom user config adds extra skill target directory when explicitly requested
            cfg_file = base / "config.json"
            save_user_config(cfg_file, skill_dirs=[str(home / ".agents/skills"), str(home / ".claude/skills")])
            synced_custom = sync_workspace(ws, home=home, config_path=cfg_file)
            self.assertEqual(len(synced_custom["skill_dirs"]), 2)
            self.assertEqual(
                sorted(p.name for p in (home / ".claude/skills").iterdir()),
                ["demo-cli", "demo-guide"],
            )

    def test_contract_rejects_missing_package_skill_and_id_collisions(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = Path(tmp)
            scaffold_skill(ws, "dup-id", "Skill first", [], [])
            # Manually create colliding package without SKILL.md
            pkg = ws / "packages/dup-id"
            pkg.mkdir(parents=True)
            (pkg / "toolpack.json").write_text('{"id":"dup-id","title":"T","description":"D","cli":{"command":"c","bin":"bin/c"}}', encoding="utf-8")

            val = validate_workspace(ws, run_cli_help=False)
            self.assertFalse(val["ok"])
            joined = "\n".join(val["errors"])
            self.assertIn("missing required SKILL.md", joined)
            self.assertIn("ID collision 'dup-id'", joined)

    def test_hand_authored_assets_open_schema_and_yaml_frontmatter_hardening(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "ws"
            home = base / "home"

            # 1. Hand-authored skill (no init-skill): folded description, YAML lists, open metadata, references/
            skill_dir = ws / "skills/hand-crafted"
            (skill_dir / "references").mkdir(parents=True)
            (skill_dir / "references/guide.md").write_text(
                "# Reference Guide\n\nAvoid writing `[[WikiLinks]]` in prose.\n",
                encoding="utf-8",
            )
            (skill_dir / "SKILL.md").write_text(
                "---\n"
                "name: hand-crafted\n"
                "description: >\n"
                "  Hand-authored skill using folded YAML\n"
                "  and standard block sequences.\n"
                "metadata:\n"
                "  owner: platform-team\n"
                "  tech_stacks:\n"
                "    - Shell\n"
                "    - Node\n"
                "---\n\n"
                "# Hand Crafted\n\n"
                "See [Reference Guide](references/guide.md). Example syntax in code:\n\n"
                "```markdown\n"
                "Do not flag [[WikiLinkInCode]] or [example](missing-in-code.md).\n"
                "```\n",
                encoding="utf-8",
            )

            # 2. Hand-authored shell package (no init-package, non-Python entrypoint + custom open-schema fields)
            pkg_dir = ws / "packages/shell-tool"
            (pkg_dir / "bin").mkdir(parents=True)
            bin_file = pkg_dir / "bin/shell-tool"
            bin_file.write_text(
                "#!/bin/sh\n"
                'if [ "${1:-}" = "--help" ]; then\n'
                '    printf "%s\\n" "usage: shell-tool [--help]"\n'
                "    exit 0\n"
                "fi\n"
                'printf "{\\"ok\\": true}\\n"\n',
                encoding="utf-8",
            )
            bin_file.chmod(0o755)
            (pkg_dir / "toolpack.json").write_text(
                json.dumps({
                    "id": "shell-tool",
                    "title": "Shell Tool",
                    "description": "Language-agnostic shell CLI",
                    "owner": "infra",
                    "version": "1.0.0",
                    "cli": {"command": "shell-tool", "bin": "bin/shell-tool"},
                }, indent=2) + "\n",
                encoding="utf-8",
            )
            (pkg_dir / "SKILL.md").write_text(
                "---\n"
                "name: shell-tool\n"
                "description: |\n"
                "  Minimal shell-based toolpack authored directly without scaffold.\n"
                "---\n\n"
                "Run `shell-tool --help` before use.\n",
                encoding="utf-8",
            )

            # 3. Hand-authored knowledge note with flow list
            note = ws / "knowledge/ops/runbook.md"
            note.parent.mkdir(parents=True)
            note.write_text(
                "---\n"
                "title: Ops Runbook # inline comment\n"
                "tech_stacks: [Shell, Linux]\n"
                "custom_priority: 1\n"
                "---\n\n"
                "Check `shell-tool --help` when troubleshooting.\n",
                encoding="utf-8",
            )

            front, _ = parse_frontmatter((skill_dir / "SKILL.md").read_text(encoding="utf-8"))
            self.assertEqual(
                front["description"],
                "Hand-authored skill using folded YAML and standard block sequences.",
            )
            self.assertEqual(front["metadata"]["tech_stacks"], ["Shell", "Node"])
            self.assertEqual(front["metadata"]["owner"], "platform-team")

            val = validate_workspace(ws)
            self.assertTrue(val["ok"], val["errors"])

            synced = sync_workspace(ws, home=home)
            self.assertEqual(len(synced["skills"]), 2)
            out = subprocess.run([str(home / ".local/bin/shell-tool")], capture_output=True, text=True, check=True)
            self.assertTrue(json.loads(out.stdout)["ok"])

            # Empty folded scalar, broken reference link, and invalid YAML syntax must be rejected
            empty_desc = ws / "skills/empty-desc"
            empty_desc.mkdir(parents=True)
            (empty_desc / "SKILL.md").write_text(
                "---\nname: empty-desc\ndescription: >\n---\n\nBody.\n",
                encoding="utf-8",
            )
            (skill_dir / "references/guide.md").write_text(
                "Broken [link](does-not-exist.md) and [[PrivateWiki]].\n",
                encoding="utf-8",
            )
            bad_yaml = ws / "knowledge/bad.md"
            bad_yaml.write_text("---\ntitle: [unclosed\n---\n\nBody.\n", encoding="utf-8")

            failed = validate_workspace(ws, run_cli_help=False)
            self.assertFalse(failed["ok"])
            joined = "\n".join(failed["errors"])
            self.assertIn("frontmatter 'description' is required", joined)
            self.assertIn("broken relative link 'does-not-exist.md'", joined)
            self.assertIn("avoid private [[WikiLinks]]", joined)
            self.assertIn("invalid YAML frontmatter", joined)

    def test_targeted_validate_subcommand_help_shadow_warnings_and_package_tests(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "ws"
            home = base / "home"
            scaffold_skill(ws, "demo-guide", "Guide description", [], ["Python"])
            scaffold_package(ws, "nested-cli", "Nested CLI", "Nested subcommands", [], ["Python"])

            # Implement nested subcommand 'db query' and declare 'db.query' in toolpack.json
            (ws / "packages/nested-cli/scripts/main.py").write_text(
                "#!/usr/bin/env python3\n"
                "import argparse\n"
                "p = argparse.ArgumentParser(prog='nested-cli')\n"
                "sub = p.add_subparsers(dest='cmd', required=True)\n"
                "db = sub.add_parser('db')\n"
                "db_sub = db.add_subparsers(dest='db_cmd', required=True)\n"
                "db_sub.add_parser('query', help='Run query')\n"
                "p.parse_args()\n",
                encoding="utf-8",
            )
            manifest_path = ws / "packages/nested-cli/toolpack.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["tools"] = [{"name": "db.query", "description": "Read-only DB query", "remote": True}]
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

            # Targeted validation only checks requested asset and reports checked items
            single = validate_workspace(ws, targets=["nested-cli"])
            self.assertTrue(single["ok"], single["errors"])
            self.assertEqual(single["counts"], {"skills": 0, "packages": 1, "knowledge": 0})
            self.assertIn("cli_subcommand_help", single["checked"])

            missing = validate_workspace(ws, run_cli_help=False, targets=["no-such-asset"])
            self.assertFalse(missing["ok"])
            self.assertIn("not found", "\n".join(missing["errors"]))

            # Drift between toolpack.json tools[].name and real CLI subcommands is caught
            manifest["tools"].append({"name": "db.nonexistent", "description": "Removed subcmd", "remote": True})
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            drift = validate_workspace(ws, targets=["nested-cli"])
            self.assertFalse(drift["ok"])
            self.assertIn("db nonexistent --help", "\n".join(drift["errors"]))
            manifest["tools"].pop()
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

            # Shadow skill warning in client-private directory (~/.dsh/skills) without touching it
            shadow_dir = home / ".dsh/skills/demo-guide"
            shadow_dir.mkdir(parents=True)
            (shadow_dir / "SKILL.md").write_text("legacy unmanaged copy\n", encoding="utf-8")
            synced = sync_workspace(ws, home=home)
            self.assertEqual(len(synced["warnings"]), 1)
            self.assertEqual(synced["warnings"][0]["kind"], "shadow_skill")
            self.assertEqual(synced["warnings"][0]["name"], "demo-guide")
            self.assertEqual((shadow_dir / "SKILL.md").read_text(encoding="utf-8"), "legacy unmanaged copy\n")

            # Package unit test discovery (packages/<id>/tests/test_*.py) and failure reporting
            tests_dir = ws / "packages/nested-cli/tests"
            tests_dir.mkdir()
            (tests_dir / "test_sample.py").write_text(
                "import unittest\n"
                "class SampleTest(unittest.TestCase):\n"
                "    def test_pass(self):\n"
                "        self.assertEqual(1 + 1, 2)\n",
                encoding="utf-8",
            )
            test_res = run_package_tests(ws)
            self.assertTrue(test_res["ok"], test_res)
            self.assertEqual(test_res["results"][0]["status"], "passed")
            self.assertEqual(main(["--root", str(ws), "test", "nested-cli"]), 0)

            (tests_dir / "test_sample.py").write_text(
                "import unittest\n"
                "class SampleTest(unittest.TestCase):\n"
                "    def test_fail(self):\n"
                "        self.fail('boom')\n",
                encoding="utf-8",
            )
            failed_tests = run_package_tests(ws, targets=["nested-cli"])
            self.assertFalse(failed_tests["ok"])
            self.assertEqual(failed_tests["results"][0]["status"], "failed")
            self.assertIn("boom", failed_tests["results"][0]["output_tail"])

    def test_windows_install_and_bootstrap_fail_fast_with_clear_message(self):
        with patch("agent_tools.bootstrap.os.name", "nt"):
            with self.assertRaisesRegex(ValueError, "native Windows is not supported yet"):
                bootstrap_workspace(ROOT)
        with tempfile.TemporaryDirectory() as tmp:
            fake_bin = Path(tmp)
            uname = fake_bin / "uname"
            uname.write_text("#!/bin/sh\nprintf 'MINGW64_NT-10.0\\n'\n", encoding="utf-8")
            uname.chmod(0o755)
            env = {**os.environ, "PATH": f"{fake_bin}{os.pathsep}{os.environ['PATH']}"}
            proc = subprocess.run(["sh", str(ROOT / "agent_tools/install.sh")], env=env, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 1)
            self.assertIn("native Windows is not supported yet", proc.stderr)

    def test_cli_list_and_validate_exit_zero(self):
        self.assertEqual(main(["--root", str(ROOT), "list"]), 0)
        self.assertEqual(main(["--root", str(ROOT), "validate"]), 0)


if __name__ == "__main__":
    unittest.main()
