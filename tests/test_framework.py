import tempfile
import unittest
from pathlib import Path

from agent_tools.__main__ import main, scaffold_package, scaffold_skill
from agent_tools.contract import validate_workspace
from agent_tools.sync import save_user_config, sync_workspace

ROOT = Path(__file__).resolve().parents[1]


class FrameworkContractTests(unittest.TestCase):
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
