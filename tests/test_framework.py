import base64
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


def cli_binary(home, command):
    name = f"{command}.cmd" if os.name == "nt" else command
    return home / ".local/bin" / name


def ps1_binary(home, command):
    return home / ".local/bin" / f"{command}.ps1"


def cli_command(binary, *args):
    return (str(binary), *args)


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
            env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home), "AGENT_TOOLS_CONFIG": str(base / "unused-config.json")}
            test_path = base / "test-path"
            test_path.mkdir()
            python3 = test_path / "python3"
            python3.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')
            python3.chmod(0o755)
            env["PATH"] = f"{test_path}{os.pathsep}{os.environ['PATH']}"

            def run(*args, cwd=base, check=True):
                return subprocess.run(args, cwd=cwd, env=env, capture_output=True,
                                      text=True, timeout=30, check=check)

            run("git", "init", "-b", "main", str(upstream))
            run("git", "add", "agent_tools", cwd=upstream)
            run("git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                "-c", "commit.gpgsign=false", "commit", "-m", "Framework", cwd=upstream)
            run("git", "clone", str(upstream), str(checkout))
            bootstrap = (sys.executable, "-B", "-m", "agent_tools", "bootstrap")
            binary = cli_binary(home, "agent-tools")
            binary.parent.mkdir(parents=True)
            foreign = base / "foreign-command"
            foreign.touch()
            binary.symlink_to(foreign)
            conflict = run(*bootstrap, cwd=checkout, check=False)
            self.assertEqual(conflict.returncode, 2, conflict.stderr)
            self.assertIn(str(binary), json.loads(conflict.stderr)["error"])
            self.assertEqual(binary.resolve(), foreign.resolve())
            self.assertFalse((home / ".agents/skills/agent-tools").exists())
            binary.unlink()

            installed = json.loads(run("sh", "agent_tools/install.sh", cwd=checkout).stdout)
            self.assertTrue(installed["ok"])
            self.assertEqual(installed["branch"], "main")
            skill = home / ".agents/skills/agent-tools/SKILL.md"
            self.assertEqual(Path(installed["skills"][0]), skill)
            self.assertEqual(Path(installed["executable"]), binary)
            skill.write_bytes(LEGACY_SKILL.encode("utf-8"))
            repeated = run(*bootstrap, cwd=checkout, check=False)
            link_detail = (f"link={os.readlink(skill.parent)} resolved={skill.parent.resolve()} "
                           f"expected={(checkout / 'packages/agent-tools').resolve()}")
            self.assertEqual(repeated.returncode, 0, f"{repeated.stderr}\n{link_detail}")
            self.assertFalse(json.loads(repeated.stdout)["created"])
            self.assertEqual(skill.read_text(encoding="utf-8"), SKILL)
            if os.name == "nt":
                powershell = run(
                    "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                    "-File", "agent_tools/install.ps1", cwd=checkout, check=False,
                )
                self.assertEqual(powershell.returncode, 0, powershell.stderr)
                self.assertTrue(json.loads(powershell.stdout)["ok"])

            run(*cli_command(binary, "init-skill", "test-guide", "--description", "Development conventions"))
            run(*cli_command(binary, "init-package", "test-cli", "--title", "Test CLI", "--description", "Demo"))
            (checkout / "knowledge/notes.md").write_text(
                '---\ntitle: Example\nbusiness_line: Example\ntech_stacks: []\n'
                'summary: Example notes\nstatus: draft\n---\n\nExample content.\n',
                encoding="utf-8",
            )
            self.assertTrue(json.loads(run(*cli_command(binary, "validate")).stdout)["ok"])
            run(*cli_command(binary, "sync"))
            inventory = json.loads(run(*cli_command(binary, "list")).stdout)
            self.assertEqual(inventory["skills"], ["test-guide"])
            self.assertEqual(inventory["packages"], ["agent-tools", "test-cli"])
            self.assertEqual(inventory["knowledge"], ["notes.md"])
            self.assertTrue((home / ".agents/skills/test-guide/SKILL.md").is_file())
            ping = run(*cli_command(cli_binary(home, "test-cli"), "ping"))
            self.assertTrue(json.loads(ping.stdout)["ok"])
            invalid = run(*cli_command(binary, "not-a-command"), check=False)
            self.assertEqual(invalid.returncode, 2)

            (test_path / "python3").write_text("#!/bin/sh\nexit 127\n")
            (test_path / "uv").write_text(
                '#!/bin/sh\nset -eu\nmkdir -p "$UV_PYTHON_BIN_DIR"\n'
                "printf '%s\\n' '#!/bin/sh' 'exec \"$AGENT_TOOLS_TEST_PYTHON\" \"$@\"' "
                '> "$UV_PYTHON_BIN_DIR/python3.12"\n'
                'chmod +x "$UV_PYTHON_BIN_DIR/python3.12"\n'
            )
            for name in ("python3", "uv"):
                (test_path / name).chmod(0o755)
            env["PATH"] = f"{test_path}{os.pathsep}{os.environ['PATH']}"
            env["AGENT_TOOLS_TEST_PYTHON"] = sys.executable
            run("git", "switch", "--detach", cwd=checkout)
            detached_run = run("sh", "agent_tools/install.sh", cwd=checkout, check=False)
            self.assertEqual(detached_run.returncode, 0, detached_run.stderr)
            detached = json.loads(detached_run.stdout)
            self.assertTrue(detached["ok"])
            self.assertEqual(detached["branch"], "")
            self.assertTrue(json.loads(run(*cli_command(binary, "validate")).stdout)["ok"])
            self.assertTrue(json.loads(run(*cli_command(cli_binary(home, "test-cli"), "ping")).stdout)["ok"])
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
            demo_cli = cli_binary(home, "demo-cli")
            if os.name == "nt":
                self.assertTrue(demo_cli.is_file())
                self.assertFalse(demo_cli.is_symlink())
            else:
                self.assertTrue(demo_cli.is_symlink())

            # Custom user config adds extra skill target directory when explicitly requested
            cfg_file = base / "config.json"
            save_user_config(cfg_file, skill_dirs=[str(home / ".agents/skills"), str(home / ".claude/skills")])
            synced_custom = sync_workspace(ws, home=home, config_path=cfg_file)
            self.assertEqual(len(synced_custom["skill_dirs"]), 2)
            self.assertEqual(
                sorted(p.name for p in (home / ".claude/skills").iterdir()),
                ["demo-cli", "demo-guide"],
            )

    @unittest.skipUnless(os.name == "nt", "Windows CLI registration")
    def test_windows_cmd_registration_preserves_foreign_files_and_cleans_owned_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "ws"
            home = base / "home"
            scaffold_package(ws, "demo-cli", "Demo CLI", "Demo read-only tool", [], ["Python"])
            source = ws / "packages/demo-cli/bin/demo-cli"
            binary = cli_binary(home, "demo-cli")
            sync_workspace(ws, home=home)
            powershell_binary = ps1_binary(home, "demo-cli")
            self.assertTrue(binary.is_file())
            self.assertTrue(powershell_binary.is_file())

            legacy = home / ".local/bin/demo-cli"
            legacy.symlink_to(source)
            foreign = home / ".local/bin/unmanaged.cmd"
            foreign.write_text("@echo off\necho user-owned\n")
            synced = sync_workspace(ws, home=home)
            self.assertIn(str(legacy), synced["removed_stale_links"])
            self.assertFalse(legacy.exists())
            self.assertEqual(foreign.read_text(), "@echo off\necho user-owned\n")

            shutil.rmtree(ws / "packages/demo-cli")
            synced = sync_workspace(ws, home=home)
            self.assertIn(str(binary), synced["removed_stale_links"])
            self.assertIn(str(powershell_binary), synced["removed_stale_links"])
            self.assertFalse(binary.exists())
            self.assertFalse(powershell_binary.exists())
            self.assertTrue(foreign.is_file())

    @unittest.skipUnless(os.name == "nt", "Windows PowerShell argument forwarding")
    def test_windows_powershell_preserves_arguments_and_exit_codes(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            ws = base / "ws"
            home = base / "home"
            scaffold_package(ws, "demo-cli", "Demo CLI", "Demo read-only tool", [], ["Python"])
            (ws / "packages/demo-cli/scripts/main.py").write_text(
                "import json\nimport sys\n\n"
                "if sys.argv[1:] == ['fail']:\n"
                "    raise SystemExit(2)\n"
                "print(json.dumps(sys.argv[1:]))\n",
                encoding="utf-8",
            )
            sync_workspace(ws, home=home)
            arguments = [
                "count", "--text", "Skills make tools reusable", "", "a  b",
                "it's", 'a "b" & c | d %OS% ^ e\\',
            ]
            quoted = " ".join("'" + arg.replace("'", "''") + "'" for arg in arguments)
            bin_dir = str(home / ".local/bin").replace("'", "''")
            script = (
                f"$env:Path = '{bin_dir};' + $env:Path\n"
                f"demo-cli {quoted}\n"
                "if ($LASTEXITCODE -ne 0) { exit 90 }\n"
                "demo-cli fail\n"
                "if ($LASTEXITCODE -ne 2) { exit 91 }\n"
            )
            encoded = base64.b64encode(script.encode("utf-16le")).decode()
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), arguments)

            cmd_arguments = [*arguments[:-1], 'a "b" & c | d ^ e\\']
            cmd = subprocess.run([str(cli_binary(home, "demo-cli")), *cmd_arguments], capture_output=True, text=True)
            self.assertEqual(cmd.returncode, 0, cmd.stderr)
            self.assertEqual(json.loads(cmd.stdout), cmd_arguments)
            failed = subprocess.run([str(cli_binary(home, "demo-cli")), "fail"], capture_output=True, text=True)
            self.assertEqual(failed.returncode, 2)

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
