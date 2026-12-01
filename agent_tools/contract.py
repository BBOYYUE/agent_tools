"""Explicit contract parsing and validation for skills/, packages/, and knowledge/."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}\Z")
MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)#]+)\)")


def parse_frontmatter(text: str):
    """Parse minimal YAML frontmatter (scalars, JSON arrays, 1-level nested dict) using stdlib."""
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        return None, text
    lines = text.splitlines()
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return None, text
    meta = {}
    section = None
    for raw in lines[1:end]:
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))
        line = raw.strip()
        if indent == 0:
            section = None
            key, sep, val = line.partition(":")
            if not sep:
                continue
            key, val = key.strip(), val.strip()
            if val == "":
                section = key
                meta[key] = {}
            else:
                meta[key] = _parse_scalar(val)
        elif section and isinstance(meta.get(section), dict):
            key, sep, val = line.partition(":")
            if sep:
                meta[section][key.strip()] = _parse_scalar(val.strip())
    rest = lines[end + 1:]
    if rest and rest[0] == "":
        rest = rest[1:]
    return meta, "\n".join(rest)


def _parse_scalar(val: str):
    if not val:
        return ""
    if (val.startswith("[") and val.endswith("]")) or (val.startswith('"') and val.endswith('"')):
        try:
            return json.loads(val)
        except ValueError:
            pass
    if val.startswith("'") and val.endswith("'") and len(val) >= 2:
        return val[1:-1].replace("''", "'")
    if val.isdigit():
        return int(val)
    return val


def _check_markdown_file(md_path: Path, expected_name: str | None = None) -> list[str]:
    errors = []
    text = md_path.read_text(encoding="utf-8")
    front, body = parse_frontmatter(text)
    if front is None:
        return [f"{md_path}: missing YAML frontmatter (--- ... ---)"]
    if "[[ " in text or "[[" in text:
        errors.append(f"{md_path}: avoid private [[WikiLinks]]; use standard relative Markdown links")
    if expected_name is not None:
        if front.get("name") != expected_name:
            errors.append(f"{md_path}: frontmatter name={front.get('name')!r} must match directory {expected_name!r}")
        if not str(front.get("description") or "").strip():
            errors.append(f"{md_path}: frontmatter 'description' is required")
    if not body.strip():
        errors.append(f"{md_path}: markdown body must not be empty")
    for target in MD_LINK_RE.findall(text):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        resolved = (md_path.parent / target).resolve()
        if not resolved.exists():
            errors.append(f"{md_path}: broken relative link '{target}'")
    return errors


def discover_assets(root: Path):
    root = root.resolve()
    skills_dir = root / "skills"
    packages_dir = root / "packages"
    knowledge_dir = root / "knowledge"

    skills = sorted(
        p for p in (skills_dir.iterdir() if skills_dir.is_dir() else [])
        if p.is_dir() and not p.name.startswith(".")
    )
    packages = sorted(
        p for p in (packages_dir.iterdir() if packages_dir.is_dir() else [])
        if p.is_dir() and not p.name.startswith(".")
    )
    notes = sorted(
        p for p in (knowledge_dir.rglob("*.md") if knowledge_dir.is_dir() else [])
        if not any(part.startswith(".") for part in p.relative_to(knowledge_dir).parts)
    )
    return {"skills": skills, "packages": packages, "knowledge": notes}


def validate_workspace(root: Path, run_cli_help: bool = True) -> dict:
    root = root.resolve()
    assets = discover_assets(root)
    errors = []
    skill_ids = set()
    package_ids = set()

    for sdir in assets["skills"]:
        sid = sdir.name
        skill_ids.add(sid)
        if not SLUG_RE.match(sid):
            errors.append(f"skills/{sid}: directory name must match {SLUG_RE.pattern}")
        skill_md = sdir / "SKILL.md"
        if not skill_md.is_file():
            errors.append(f"skills/{sid}: missing required SKILL.md")
        else:
            errors.extend(_check_markdown_file(skill_md, expected_name=sid))
        if (sdir / "toolpack.json").exists() or (sdir / "bin").exists():
            errors.append(f"skills/{sid}: executable tools belong in packages/{sid}/, not skills/")

    for pdir in assets["packages"]:
        pid = pdir.name
        package_ids.add(pid)
        if not SLUG_RE.match(pid):
            errors.append(f"packages/{pid}: directory name must match {SLUG_RE.pattern}")
        manifest_path = pdir / "toolpack.json"
        skill_md = pdir / "SKILL.md"
        if not manifest_path.is_file():
            errors.append(f"packages/{pid}: missing required toolpack.json")
            continue
        if not skill_md.is_file():
            errors.append(f"packages/{pid}: missing required SKILL.md (explicit tool usage guide)")
        else:
            errors.extend(_check_markdown_file(skill_md, expected_name=pid))

        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            errors.append(f"{manifest_path}: invalid JSON ({exc})")
            continue
        if manifest.get("id") != pid:
            errors.append(f"{manifest_path}: id={manifest.get('id')!r} must match directory {pid!r}")
        for req_key in ("title", "description"):
            if not str(manifest.get(req_key) or "").strip():
                errors.append(f"{manifest_path}: '{req_key}' is required")
        cli = manifest.get("cli")
        if not isinstance(cli, dict) or not cli.get("command") or not cli.get("bin"):
            errors.append(f"{manifest_path}: 'cli.command' and 'cli.bin' are required")
            continue
        bin_path = (pdir / cli["bin"]).resolve()
        if not bin_path.is_file():
            errors.append(f"{manifest_path}: cli.bin '{cli['bin']}' does not exist")
        elif not os.access(bin_path, os.X_OK):
            errors.append(f"{bin_path}: CLI entrypoint is not executable (chmod +x required)")
        elif run_cli_help:
            # Verify execution through a symlink in another directory to catch $0 path bugs
            with tempfile.TemporaryDirectory() as tmp:
                sym = Path(tmp) / str(cli["command"])
                sym.symlink_to(bin_path)
                try:
                    command = [str(sym), "--help"]
                    if os.name == "nt":
                        command = [sys.executable, "-B", str(sym), "--help"]
                    proc = subprocess.run(command, capture_output=True, text=True, timeout=15)
                    if proc.returncode != 0:
                        errors.append(f"{bin_path}: '--help' via symlink exited {proc.returncode}: {proc.stderr.strip()[:200]}")
                except (OSError, subprocess.TimeoutExpired) as exc:
                    errors.append(f"{bin_path}: '--help' failed ({exc})")

    collisions = sorted(skill_ids & package_ids)
    for dup in collisions:
        errors.append(f"ID collision '{dup}': exists in both skills/{dup} and packages/{dup}")

    for note in assets["knowledge"]:
        errors.extend(_check_markdown_file(note, expected_name=None))

    return {
        "ok": not errors,
        "root": str(root),
        "counts": {
            "skills": len(assets["skills"]),
            "packages": len(assets["packages"]),
            "knowledge": len(assets["knowledge"]),
        },
        "errors": errors,
    }
