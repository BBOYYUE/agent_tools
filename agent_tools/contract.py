"""Explicit contract parsing and validation for skills/, packages/, and knowledge/."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}\Z")
MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)#\s]+)(?:\s+[^)]*)?\)")
FENCED_CODE_RE = re.compile(r"(?m)^ {0,3}(`{3,}|~{3,})[^\n]*\n.*?(?:^ {0,3}\1[ \t]*$|\Z)", re.DOTALL)
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
BLOCK_SCALAR_RE = re.compile(r"^([|>])([-+]?)$")


def parse_frontmatter(text: str):
    """Parse YAML frontmatter subset (mappings, sequences, block scalars, flow arrays/dicts) using stdlib."""
    if not text.startswith("---\n") and not text.startswith("---\r\n"):
        return None, text
    lines = text.splitlines()
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == "---"), None)
    if end is None:
        return None, text
    fm_lines = lines[1:end]
    meta, next_idx = _parse_yaml_mapping(fm_lines, 0, 0)
    next_idx = _skip_ignorable(fm_lines, next_idx)
    if next_idx < len(fm_lines):
        raise ValueError(f"line {next_idx + 2}: unexpected content")
    rest = lines[end + 1:]
    if rest and rest[0] == "":
        rest = rest[1:]
    return meta, "\n".join(rest)


def _line_indent(raw: str, lineno: int) -> int:
    stripped = raw.lstrip(" \t")
    prefix = raw[:len(raw) - len(stripped)]
    if "\t" in prefix:
        raise ValueError(f"line {lineno}: tabs are not allowed for YAML indentation")
    return len(prefix)


def _skip_ignorable(lines: list[str], idx: int) -> int:
    while idx < len(lines):
        stripped = lines[idx].strip()
        if not stripped or stripped.startswith("#"):
            idx += 1
            continue
        break
    return idx


def _split_key_value(line: str):
    """Split 'key: value' only when ':' is unquoted and followed by whitespace or end-of-line."""
    in_single = False
    in_double = False
    escaped = False
    for i, ch in enumerate(line):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == ":" and not in_single and not in_double:
            if i + 1 == len(line) or line[i + 1] in (" ", "\t"):
                key = line[:i].strip()
                if not key:
                    return None, None
                if (key.startswith('"') and key.endswith('"')) or (key.startswith("'") and key.endswith("'")):
                    key = _parse_scalar(key)
                return str(key), line[i + 1:].strip()
    return None, None


def _strip_inline_comment(val: str) -> str:
    in_single = False
    in_double = False
    escaped = False
    for i, ch in enumerate(val):
        if escaped:
            escaped = False
            continue
        if ch == "\\" and in_double:
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
        elif ch == '"' and not in_single:
            in_double = not in_double
        elif ch == "#" and not in_single and not in_double and (i == 0 or val[i - 1] in (" ", "\t")):
            return val[:i].rstrip()
    return val.strip()


def _parse_block_scalar(lines: list[str], idx: int, parent_indent: int, style: str, chomp: str):
    collected = []
    while idx < len(lines):
        raw = lines[idx]
        if not raw.strip():
            collected.append((None, ""))
            idx += 1
            continue
        indent = _line_indent(raw, idx + 2)
        if indent <= parent_indent:
            break
        collected.append((indent, raw))
        idx += 1

    non_empty_indents = [ind for ind, _ in collected if ind is not None]
    if not non_empty_indents:
        return "", idx
    block_indent = min(non_empty_indents)
    normalized = ["" if ind is None else raw[block_indent:] for ind, raw in collected]
    while normalized and normalized[-1] == "" and chomp != "+":
        normalized.pop()

    if style == "|":
        result = "\n".join(normalized)
    else:
        paragraphs = []
        current = []
        for item in normalized:
            if item == "":
                if current:
                    paragraphs.append(" ".join(current))
                    current = []
                paragraphs.append("")
            elif item.startswith(" "):
                if current:
                    paragraphs.append(" ".join(current))
                    current = []
                paragraphs.append(item)
            else:
                current.append(item)
        if current:
            paragraphs.append(" ".join(current))
        folded_parts = []
        i = 0
        while i < len(paragraphs):
            if paragraphs[i] == "":
                empty_count = 0
                while i < len(paragraphs) and paragraphs[i] == "":
                    empty_count += 1
                    i += 1
                folded_parts.append("\n" * empty_count)
            else:
                if folded_parts and not folded_parts[-1].endswith("\n"):
                    folded_parts.append("\n")
                folded_parts.append(paragraphs[i])
                i += 1
        result = "".join(folded_parts)

    if chomp == "+":
        result += "\n"
    return result, idx


def _parse_yaml_sequence(lines: list[str], idx: int, seq_indent: int):
    items = []
    while True:
        idx = _skip_ignorable(lines, idx)
        if idx >= len(lines):
            break
        indent = _line_indent(lines[idx], idx + 2)
        if indent < seq_indent:
            break
        if indent > seq_indent:
            raise ValueError(f"line {idx + 2}: unexpected indentation in sequence")
        line = lines[idx][indent:]
        if not (line == "-" or line.startswith("- ")):
            break
        rest = _strip_inline_comment(line[1:].strip())
        idx += 1
        if rest == "":
            peek = _skip_ignorable(lines, idx)
            if peek >= len(lines) or _line_indent(lines[peek], peek + 2) <= seq_indent:
                items.append("")
            else:
                val, idx = _parse_yaml_node(lines, peek, _line_indent(lines[peek], peek + 2))
                items.append(val)
        else:
            key, val_str = _split_key_value(rest)
            if key is not None:
                entry = {}
                val, idx = _resolve_mapping_value(lines, idx, seq_indent + 2, val_str, idx - 1)
                entry[key] = val
                peek = _skip_ignorable(lines, idx)
                if peek < len(lines) and _line_indent(lines[peek], peek + 2) > seq_indent:
                    extra, idx = _parse_yaml_mapping(lines, peek, _line_indent(lines[peek], peek + 2))
                    entry.update(extra)
                items.append(entry)
            else:
                items.append(_parse_scalar(rest, lineno=idx + 1))
    return items, idx


def _resolve_mapping_value(lines: list[str], idx: int, parent_indent: int, val_str: str, key_line_idx: int):
    val_str = _strip_inline_comment(val_str)
    m = BLOCK_SCALAR_RE.match(val_str)
    if m:
        return _parse_block_scalar(lines, idx, parent_indent, m.group(1), m.group(2))
    if val_str != "":
        return _parse_scalar(val_str, lineno=key_line_idx + 2), idx

    peek = _skip_ignorable(lines, idx)
    if peek >= len(lines):
        return "", idx
    next_indent = _line_indent(lines[peek], peek + 2)
    next_line = lines[peek][next_indent:]
    if next_indent > parent_indent:
        return _parse_yaml_node(lines, peek, next_indent)
    if next_indent == parent_indent and (next_line == "-" or next_line.startswith("- ")):
        return _parse_yaml_sequence(lines, peek, next_indent)
    return "", idx


def _parse_yaml_node(lines: list[str], idx: int, indent: int):
    line = lines[idx][indent:]
    if line == "-" or line.startswith("- "):
        return _parse_yaml_sequence(lines, idx, indent)
    return _parse_yaml_mapping(lines, idx, indent)


def _parse_yaml_mapping(lines: list[str], idx: int, map_indent: int):
    meta = {}
    while True:
        idx = _skip_ignorable(lines, idx)
        if idx >= len(lines):
            break
        indent = _line_indent(lines[idx], idx + 2)
        if indent < map_indent:
            break
        if indent > map_indent:
            raise ValueError(f"line {idx + 2}: unexpected indentation")
        line = lines[idx][indent:]
        key, val_str = _split_key_value(line)
        if key is None:
            raise ValueError(f"line {idx + 2}: expected 'key: value'")
        key_line_idx = idx
        idx += 1
        meta[key], idx = _resolve_mapping_value(lines, idx, map_indent, val_str, key_line_idx)
    return meta, idx


def _split_flow_items(inner: str) -> list[str]:
    items = []
    buf = []
    depth = 0
    in_single = False
    in_double = False
    escaped = False
    for ch in inner:
        if escaped:
            buf.append(ch)
            escaped = False
            continue
        if ch == "\\" and in_double:
            buf.append(ch)
            escaped = True
            continue
        if ch == "'" and not in_double:
            in_single = not in_single
            buf.append(ch)
        elif ch == '"' and not in_single:
            in_double = not in_double
            buf.append(ch)
        elif not in_single and not in_double:
            if ch in ("[", "{"):
                depth += 1
                buf.append(ch)
            elif ch in ("]", "}"):
                depth -= 1
                buf.append(ch)
            elif ch == "," and depth == 0:
                items.append("".join(buf).strip())
                buf = []
            else:
                buf.append(ch)
        else:
            buf.append(ch)
    if in_single or in_double or depth != 0:
        raise ValueError("unclosed quote or bracket in flow collection")
    tail = "".join(buf).strip()
    if tail:
        items.append(tail)
    return items


def _parse_scalar(val: str, lineno: int | None = None):
    if not val:
        return ""
    loc = f"line {lineno}: " if lineno is not None else ""
    if val.startswith("["):
        if not val.endswith("]"):
            raise ValueError(f"{loc}unclosed '[' in value")
        try:
            return json.loads(val)
        except ValueError:
            inner = val[1:-1].strip()
            if not inner:
                return []
            return [_parse_scalar(item, lineno=lineno) for item in _split_flow_items(inner)]
    if val.startswith("{"):
        if not val.endswith("}"):
            raise ValueError(f"{loc}unclosed '{{' in value")
        try:
            return json.loads(val)
        except ValueError as exc:
            raise ValueError(f"{loc}invalid inline mapping ({exc})") from exc
    if val.startswith('"'):
        if not val.endswith('"') or len(val) < 2:
            raise ValueError(f"{loc}unclosed double quote")
        try:
            return json.loads(val)
        except ValueError as exc:
            raise ValueError(f"{loc}invalid double-quoted string ({exc})") from exc
    if val.startswith("'"):
        if not val.endswith("'") or len(val) < 2:
            raise ValueError(f"{loc}unclosed single quote")
        return val[1:-1].replace("''", "'")
    low = val.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low in ("null", "~"):
        return None
    if val.isdigit() or (val.startswith("-") and len(val) > 1 and val[1:].isdigit()):
        return int(val)
    return val


def _strip_code_from_markdown(text: str) -> str:
    without_fences = FENCED_CODE_RE.sub("", text)
    return INLINE_CODE_RE.sub("", without_fences)


def _check_markdown_links(md_path: Path, prose: str) -> list[str]:
    errors = []
    if "[[" in prose:
        errors.append(f"{md_path}: avoid private [[WikiLinks]]; use standard relative Markdown links")
    for target in MD_LINK_RE.findall(prose):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        resolved = (md_path.parent / target).resolve()
        if not resolved.exists():
            errors.append(f"{md_path}: broken relative link '{target}'")
    return errors


def _check_markdown_file(md_path: Path, expected_name: str | None = None) -> list[str]:
    errors = []
    text = md_path.read_text(encoding="utf-8")
    try:
        front, body = parse_frontmatter(text)
    except ValueError as exc:
        return [f"{md_path}: invalid YAML frontmatter ({exc})"]
    if front is None:
        return [f"{md_path}: missing YAML frontmatter (--- ... ---)"]
    if expected_name is not None:
        if front.get("name") != expected_name:
            errors.append(f"{md_path}: frontmatter name={front.get('name')!r} must match directory {expected_name!r}")
        if not str(front.get("description") or "").strip():
            errors.append(f"{md_path}: frontmatter 'description' is required")
    if not body.strip():
        errors.append(f"{md_path}: markdown body must not be empty")
    errors.extend(_check_markdown_links(md_path, _strip_code_from_markdown(body)))
    return errors


def _check_reference_files(asset_dir: Path) -> list[str]:
    refs_dir = asset_dir / "references"
    if not refs_dir.is_dir():
        return []
    errors = []
    for ref_md in sorted(refs_dir.rglob("*.md")):
        if any(part.startswith(".") for part in ref_md.relative_to(refs_dir).parts):
            continue
        text = ref_md.read_text(encoding="utf-8")
        if not text.strip():
            errors.append(f"{ref_md}: reference markdown must not be empty")
            continue
        errors.extend(_check_markdown_links(ref_md, _strip_code_from_markdown(text)))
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


def _resolve_targets(root: Path, assets: dict, targets: list[str] | None):
    if not targets:
        return assets["skills"], assets["packages"], assets["knowledge"], []

    skills_by_id = {p.name: p for p in assets["skills"]}
    packages_by_id = {p.name: p for p in assets["packages"]}
    notes_by_rel = {p.relative_to(root).as_posix(): p for p in assets["knowledge"]}

    sel_skills = {}
    sel_packages = {}
    sel_notes = {}
    missing = []

    for raw in targets:
        norm = raw.strip().rstrip("/")
        if not norm:
            continue
        matched = False
        cand_path = Path(norm)
        rel = None
        if cand_path.is_absolute():
            try:
                rel = cand_path.resolve().relative_to(root).as_posix()
            except ValueError:
                rel = None
        else:
            rel = norm

        if norm in skills_by_id:
            sel_skills[norm] = skills_by_id[norm]
            matched = True
        if norm in packages_by_id:
            sel_packages[norm] = packages_by_id[norm]
            matched = True
        if rel:
            if rel.startswith("skills/"):
                sid = rel.split("/", 2)[1]
                if sid in skills_by_id:
                    sel_skills[sid] = skills_by_id[sid]
                    matched = True
            elif rel.startswith("packages/"):
                pid = rel.split("/", 2)[1]
                if pid in packages_by_id:
                    sel_packages[pid] = packages_by_id[pid]
                    matched = True
            elif rel in notes_by_rel:
                sel_notes[rel] = notes_by_rel[rel]
                matched = True
            elif rel.startswith("knowledge/"):
                prefix = rel + "/"
                prefix_hits = {k: v for k, v in notes_by_rel.items() if k.startswith(prefix)}
                if prefix_hits:
                    sel_notes.update(prefix_hits)
                    matched = True

        if not matched:
            missing.append(f"target '{raw}' not found in skills/, packages/, or knowledge/")

    return (
        [sel_skills[k] for k in sorted(sel_skills)],
        [sel_packages[k] for k in sorted(sel_packages)],
        [sel_notes[k] for k in sorted(sel_notes)],
        missing,
    )


def _subcommand_help_tokens(tool_entry: dict) -> list[str] | None:
    help_args = tool_entry.get("help_args")
    if help_args is False:
        return None
    if isinstance(help_args, list) and all(isinstance(x, str) and x for x in help_args):
        return help_args
    raw_name = str(tool_entry.get("name") or "").strip()
    if not raw_name:
        return None
    tokens = raw_name.replace(".", " ").split()
    return [*tokens, "--help"] if tokens else None


def validate_workspace(
    root: Path,
    run_cli_help: bool = True,
    targets: list[str] | None = None,
    check_subcommands: bool = True,
) -> dict:
    root = root.resolve()
    assets = discover_assets(root)
    errors = []
    skill_ids = {p.name for p in assets["skills"]}
    package_ids = {p.name for p in assets["packages"]}

    target_skills, target_packages, target_notes, target_errors = _resolve_targets(root, assets, targets)
    errors.extend(target_errors)

    for sdir in target_skills:
        sid = sdir.name
        if not SLUG_RE.match(sid):
            errors.append(f"skills/{sid}: directory name must match {SLUG_RE.pattern}")
        skill_md = sdir / "SKILL.md"
        if not skill_md.is_file():
            errors.append(f"skills/{sid}: missing required SKILL.md")
        else:
            errors.extend(_check_markdown_file(skill_md, expected_name=sid))
        errors.extend(_check_reference_files(sdir))
        if (sdir / "toolpack.json").exists() or (sdir / "bin").exists():
            errors.append(f"skills/{sid}: executable tools belong in packages/{sid}/, not skills/")

    for pdir in target_packages:
        pid = pdir.name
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
        errors.extend(_check_reference_files(pdir))

        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except ValueError as exc:
            errors.append(f"{manifest_path}: invalid JSON ({exc})")
            continue
        if not isinstance(manifest, dict):
            errors.append(f"{manifest_path}: manifest root must be a JSON object")
            continue
        if manifest.get("id") != pid:
            errors.append(f"{manifest_path}: id={manifest.get('id')!r} must match directory {pid!r}")
        for req_key in ("title", "description"):
            if not str(manifest.get(req_key) or "").strip():
                errors.append(f"{manifest_path}: '{req_key}' is required")

        tools_decl = manifest.get("tools")
        valid_tools = []
        if tools_decl is not None:
            if not isinstance(tools_decl, list):
                errors.append(f"{manifest_path}: 'tools' must be a list when provided")
            else:
                for idx, entry in enumerate(tools_decl):
                    if not isinstance(entry, dict) or not str(entry.get("name") or "").strip() or not str(entry.get("description") or "").strip():
                        errors.append(f"{manifest_path}: tools[{idx}] must be an object with non-empty 'name' and 'description'")
                    else:
                        valid_tools.append(entry)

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
                    proc = subprocess.run([str(sym), "--help"], capture_output=True, text=True, timeout=15)
                    if proc.returncode != 0:
                        errors.append(f"{bin_path}: '--help' via symlink exited {proc.returncode}: {proc.stderr.strip()[:200]}")
                    elif check_subcommands:
                        for entry in valid_tools:
                            sub_args = _subcommand_help_tokens(entry)
                            if not sub_args:
                                continue
                            sub_proc = subprocess.run([str(sym), *sub_args], capture_output=True, text=True, timeout=15)
                            if sub_proc.returncode != 0:
                                rendered = " ".join(sub_args)
                                errors.append(
                                    f"{bin_path}: '{rendered}' (from tools entry {entry['name']!r}) exited {sub_proc.returncode}: "
                                    f"{sub_proc.stderr.strip()[:200]}"
                                )
                except (OSError, subprocess.TimeoutExpired) as exc:
                    errors.append(f"{bin_path}: '--help' failed ({exc})")

    collisions = sorted(skill_ids & package_ids)
    for dup in collisions:
        if not targets or any(p.name == dup for p in target_skills) or any(p.name == dup for p in target_packages):
            errors.append(f"ID collision '{dup}': exists in both skills/{dup} and packages/{dup}")

    for note in target_notes:
        errors.extend(_check_markdown_file(note, expected_name=None))

    checked = [
        "slug_and_uniqueness",
        "frontmatter_yaml",
        "markdown_links_and_wikilinks",
        "reference_docs",
        "toolpack_manifest",
    ]
    if run_cli_help:
        checked.append("cli_symlink_help")
        if check_subcommands:
            checked.append("cli_subcommand_help")

    result = {
        "ok": not errors,
        "root": str(root),
        "checked": checked,
        "counts": {
            "skills": len(target_skills),
            "packages": len(target_packages),
            "knowledge": len(target_notes),
        },
        "errors": errors,
    }
    if targets:
        result["targets"] = list(targets)
    return result


def _package_test_command(pdir: Path) -> list[str] | None:
    manifest_path = pdir / "toolpack.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except ValueError:
            manifest = None
        if isinstance(manifest, dict) and "test" in manifest:
            spec = manifest["test"]
            if spec is False or spec is None:
                return None
            if isinstance(spec, list) and spec and all(isinstance(x, str) and x for x in spec):
                return spec
            if isinstance(spec, dict) and isinstance(spec.get("command"), str) and spec["command"].strip():
                extra = spec.get("args") or []
                if not isinstance(extra, list) or not all(isinstance(x, str) for x in extra):
                    raise ValueError(f"{manifest_path}: 'test.args' must be a list of strings")
                return [spec["command"].strip(), *extra]
            raise ValueError(f"{manifest_path}: 'test' must be a command list or {{'command': ..., 'args': [...]}}")

    tests_dir = pdir / "tests"
    if tests_dir.is_dir() and any(tests_dir.rglob("test*.py")):
        return [sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests"]
    return None


def run_package_tests(root: Path, targets: list[str] | None = None) -> dict:
    root = root.resolve()
    packages = {p.name: p for p in discover_assets(root)["packages"]}
    selected = []
    results = []

    if targets:
        for raw in targets:
            norm = raw.strip().rstrip("/")
            if norm.startswith("packages/"):
                norm = norm.split("/", 2)[1]
            if norm in packages:
                if norm not in selected:
                    selected.append(norm)
            else:
                results.append({"package": raw, "ok": False, "status": "not_found", "error": f"package '{raw}' not found"})
    else:
        selected = sorted(packages)

    for pid in selected:
        pdir = packages[pid]
        cmd = _package_test_command(pdir)
        if cmd is None:
            results.append({"package": pid, "ok": True, "status": "skipped_no_tests"})
            continue
        try:
            proc = subprocess.run(cmd, cwd=pdir, capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as exc:
            results.append({"package": pid, "ok": False, "status": "error", "command": cmd, "error": str(exc)})
            continue
        entry = {
            "package": pid,
            "ok": proc.returncode == 0,
            "status": "passed" if proc.returncode == 0 else "failed",
            "exit_code": proc.returncode,
            "command": cmd,
        }
        if proc.returncode != 0:
            detail = (proc.stderr.strip() or proc.stdout.strip())[-1000:]
            entry["output_tail"] = detail
        results.append(entry)

    return {
        "ok": all(r["ok"] for r in results),
        "root": str(root),
        "results": results,
    }
