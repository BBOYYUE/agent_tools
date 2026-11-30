import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from agent_tools.__main__ import main, scaffold_package, scaffold_skill
from agent_tools.bootstrap import LEGACY_SKILL, SKILL
from agent_tools.contract import validate_workspace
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
                                      text=True, timeout=30, check=check)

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
            skill.write_text(LEGACY_SKILL, encoding="utf-8")
            self.assertFalse(json.loads(run(*bootstrap, cwd=checkout).stdout)["created"])
            self.assertEqual(skill.read_text(encoding="utf-8"), SKILL)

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

    def test_cli_list_and_validate_exit_zero(self):
        self.assertEqual(main(["--root", str(ROOT), "list"]), 0)
        self.assertEqual(main(["--root", str(ROOT), "validate"]), 0)


if __name__ == "__main__":
    unittest.main()
