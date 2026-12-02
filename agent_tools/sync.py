"""Configurable symlink discovery engine for skills/ and packages/."""
import json
import os
from pathlib import Path
import stat

DEFAULT_CONFIG_PATH = Path.home() / ".config/agent-tools/config.json"
KNOWN_CLIENT_SKILL_DIRS = (
    ".dsh/skills",
    ".claude/skills",
    ".codex/skills",
    ".config/agents/skills",
    ".gemini/config/skills",
)


def resolve_targets(root: Path, home: Path = None, skill_dirs: list[str] = None, bin_dir: str = None, config_path: Path = None):
    home = (home or Path.home()).expanduser()
    cfg = {}
    for candidate in (
        config_path,
        Path(os.environ.get("AGENT_TOOLS_CONFIG")) if os.environ.get("AGENT_TOOLS_CONFIG") else None,
        root / ".agent-tools.local.json",
        home / ".config/agent-tools/config.json",
    ):
        if candidate and Path(candidate).expanduser().is_file():
            cfg = json.loads(Path(candidate).expanduser().read_text(encoding="utf-8"))
            break

    raw_skills = skill_dirs if skill_dirs else cfg.get("skill_dirs") or [str(home / ".agents/skills")]
    raw_bin = bin_dir or cfg.get("bin_dir") or str(home / ".local/bin")
    resolved_skills = [Path(p).expanduser() for p in raw_skills]
    resolved_bin = Path(raw_bin).expanduser()
    return resolved_skills, resolved_bin


def save_user_config(config_path: Path, skill_dirs: list[str] = None, bin_dir: str = None) -> dict:
    config_path = config_path.expanduser()
    current = {}
    if config_path.is_file():
        current = json.loads(config_path.read_text(encoding="utf-8"))
    if skill_dirs is not None:
        current["skill_dirs"] = skill_dirs
    if bin_dir is not None:
        current["bin_dir"] = bin_dir
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"config_path": str(config_path), **current}


def _owned_symlink(link: Path, owned_roots: tuple[Path, ...]) -> bool:
    if not link.is_symlink():
        return False
    try:
        raw = Path(os.readlink(link))
        target = (raw if raw.is_absolute() else (link.parent / raw)).resolve(strict=False)
    except OSError:
        return False
    return any(target == r or r in target.parents for r in owned_roots)


def _sync_link(source: Path, dest: Path, owned_roots: tuple[Path, ...], check_only: bool) -> str:
    if dest.is_symlink():
        try:
            raw = Path(os.readlink(dest))
            current = (raw if raw.is_absolute() else (dest.parent / raw)).resolve(strict=False)
        except OSError:
            current = None
        if current == source.resolve(strict=False):
            return "ok"
        if not _owned_symlink(dest, owned_roots):
            return f"skipped_external_symlink:{dest}"
        if not check_only:
            dest.unlink()
            dest.symlink_to(source)
        return "would_update" if check_only else "updated"
    if dest.exists():
        return f"conflict_existing_path:{dest}"
    if not check_only:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.symlink_to(source)
    return "would_link" if check_only else "linked"


def _detect_shadow_skills(home: Path, target_skill_dirs: list[Path], skill_sources: dict[str, Path]) -> list[dict]:
    """Read-only check for same-named skills in client-private directories that could shadow synced skills."""
    synced_dirs = {p.resolve(strict=False) for p in target_skill_dirs}
    warnings = []
    for rel in KNOWN_CLIENT_SKILL_DIRS:
        client_dir = home / rel
        try:
            if client_dir.resolve(strict=False) in synced_dirs or not client_dir.is_dir():
                continue
            for name, src in sorted(skill_sources.items()):
                candidate = client_dir / name
                if not (candidate.is_symlink() or candidate.exists()):
                    continue
                if candidate.is_symlink():
                    raw = Path(os.readlink(candidate))
                    resolved = (raw if raw.is_absolute() else (candidate.parent / raw)).resolve(strict=False)
                    if resolved == src.resolve(strict=False):
                        continue
                warnings.append({
                    "kind": "shadow_skill",
                    "name": name,
                    "shadow_path": str(candidate),
                    "canonical_source": str(src),
                })
        except OSError:
            continue
    return warnings


def sync_workspace(root: Path, home: Path = None, skill_dirs: list[str] = None, bin_dir: str = None,
                   config_path: Path = None, check_only: bool = False) -> dict:
    root = root.resolve()
    resolved_home = (home or Path.home()).expanduser()
    skills_root = root / "skills"
    packages_root = root / "packages"
    owned_roots = (skills_root, packages_root)
    target_skill_dirs, target_bin_dir = resolve_targets(
        root, home=resolved_home, skill_dirs=skill_dirs, bin_dir=bin_dir, config_path=config_path,
    )

    # 1. Explicit 1:1 skill directories: skills/<id>/SKILL.md + packages/<id>/SKILL.md
    skill_sources: dict[str, Path] = {}
    if skills_root.is_dir():
        for skill_md in sorted(skills_root.glob("*/SKILL.md")):
            if not skill_md.parent.name.startswith("."):
                skill_sources[skill_md.parent.name] = skill_md.parent
    if packages_root.is_dir():
        for pkg_skill_md in sorted(packages_root.glob("*/SKILL.md")):
            if not pkg_skill_md.parent.name.startswith("."):
                if pkg_skill_md.parent.name in skill_sources:
                    raise ValueError(f"Duplicate skill/package id: {pkg_skill_md.parent.name}")
                skill_sources[pkg_skill_md.parent.name] = pkg_skill_md.parent

    # 2. Explicit CLI binaries from packages/*/toolpack.json
    binaries: dict[str, Path] = {}
    if packages_root.is_dir():
        for manifest_path in sorted(packages_root.glob("*/toolpack.json")):
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            cli = manifest.get("cli") or {}
            cmd = str(cli.get("command") or "").strip()
            rel_bin = str(cli.get("bin") or "").strip()
            if cmd and rel_bin:
                bin_path = (manifest_path.parent / rel_bin).resolve()
                if bin_path.is_file():
                    if not check_only:
                        mode = bin_path.stat().st_mode
                        bin_path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
                    binaries[cmd] = bin_path

    skill_results = []
    removed = []
    for sdir in target_skill_dirs:
        if sdir.is_dir():
            for child in sorted(sdir.iterdir()):
                if child.name not in skill_sources and _owned_symlink(child, owned_roots):
                    if not check_only:
                        child.unlink()
                    removed.append(str(child))
        for name, src in sorted(skill_sources.items()):
            status = _sync_link(src, sdir / name, owned_roots, check_only)
            skill_results.append({"name": name, "source": str(src), "target": str(sdir / name), "status": status})

    bin_results = []
    if target_bin_dir.is_dir():
        for child in sorted(target_bin_dir.iterdir()):
            if child.name not in binaries and _owned_symlink(child, (packages_root,)):
                if not check_only:
                    child.unlink()
                removed.append(str(child))
    for cmd, bin_path in sorted(binaries.items()):
        status = _sync_link(bin_path, target_bin_dir / cmd, (packages_root,), check_only)
        bin_results.append({"command": cmd, "source": str(bin_path), "target": str(target_bin_dir / cmd), "status": status})

    warnings = _detect_shadow_skills(resolved_home, target_skill_dirs, skill_sources)

    return {
        "root": str(root),
        "check_only": check_only,
        "skill_dirs": [str(p) for p in target_skill_dirs],
        "bin_dir": str(target_bin_dir),
        "skills": skill_results,
        "binaries": bin_results,
        "removed_stale_links": removed,
        "warnings": warnings,
    }
