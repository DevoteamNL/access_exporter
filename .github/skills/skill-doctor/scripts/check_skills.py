#!/usr/bin/env python3
"""skill-doctor: find out why Claude Code skills don't load or don't trigger.

Scans every place Claude Code looks for skills (personal, project, plugins),
checks each SKILL.md against the Agent Skills spec and Claude Code's own rules,
and flags problems that fail silently: wrong file name, bad frontmatter, typo'd
keys, descriptions that never say when to use the skill, and skills whose
descriptions overlap so much that Claude may pick the wrong one.

Standard library only. Usage:
    python3 check_skills.py                 # scan default locations
    python3 check_skills.py PATH [PATH...]  # scan specific skill folders or roots
    python3 check_skills.py --json          # machine-readable output
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SPEC_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}
CLAUDE_CODE_KEYS = {
    "when_to_use", "argument-hint", "disable-model-invocation", "user-invocable",
    "model", "paths", "context", "agent", "hooks", "effort", "shell",
}
HYPHEN_KEYS = {"allowed-tools", "disable-model-invocation", "argument-hint", "user-invocable"}
LISTING_LIMIT = 1536
STOP = set("""a an and are as at be by can for from has have how i if in into is it its of on or
that the their them then this to use used uses using when whenever which with you your user users
skill skills claude code asks ask wants want help helps""".split())


def issue(level, title, detail, line=None):
    d = {"level": level, "title": title, "detail": detail}
    if line:
        d["line"] = line
    return d


# ---------------------------------------------------------------- frontmatter
def parse_frontmatter(text: str):
    """Small, forgiving YAML-subset parser that reports what real YAML would choke on."""
    out = []
    if text.startswith("﻿"):
        out.append(issue("error", "File starts with a byte-order mark (BOM)",
                         "Save it as UTF-8 without BOM; the invisible character before --- hides the frontmatter."))
        text = text[1:]
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        first = next((i for i, l in enumerate(lines) if l.strip() == "---"), -1)
        if first > 0 and all(not l.strip() for l in lines[:first]):
            out.append(issue("error", "Blank line(s) before the frontmatter",
                             f"SKILL.md must start with --- on line 1. Delete the {first} empty line(s) above it."))
            lines = lines[first:]
        else:
            out.append(issue("error", "Missing YAML frontmatter",
                             "Line 1 must be ---, then name: and description:, then a closing ---. "
                             "Without it Claude Code does not recognize the skill."))
            return None, None, out, lines
    elif lines[0] != "---":
        out.append(issue("warn", "Extra spaces on the opening --- line", "Use exactly three dashes on line 1."))
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), -1)
    if end == -1:
        out.append(issue("error", "Frontmatter is never closed", "Add a line with just --- after the last field."))
        return None, None, out, lines

    fields, order, current = {}, [], None
    for j, raw in enumerate(lines[1:end]):
        ln = j + 2
        if re.match(r"^ *\t", raw):
            out.append(issue("error", "Tab character in frontmatter", "YAML does not allow tabs for indentation.", ln))
            continue
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        m = re.match(r"^([A-Za-z0-9_-]+):(.*)$", raw)
        if m and not raw[0].isspace():
            current, v = m.group(1), m.group(2).strip()
            if current in fields:
                out.append(issue("error", f'Duplicate key "{current}"', "Each key may appear only once.", ln))
            order.append(current)
            if re.match(r"^[>|][+-]?$", v):
                fields[current] = {"value": "", "line": ln, "block": True}
                continue
            if v[:1] in ("'", '"'):
                q = v[0]
                if len(v) < 2 or v[-1] != q:
                    out.append(issue("error", f'Unclosed quote in "{current}"',
                                     f"The value starts with {q} but does not end with it on the same line.", ln))
                v = v[1:-1]
            elif re.search(r": |:$", v) and not v.startswith(("[", "{")):
                out.append(issue("error", f'Unquoted colon in "{current}"',
                                 "A colon followed by a space breaks YAML, so the whole frontmatter can fail to load "
                                 "(common in trigger phrases like 'Use when the user asks: ...'). "
                                 f'Wrap the value in double quotes: {current}: "{v[:60]}..." '
                                 f"or use a folded block: {current}: > followed by the text on indented lines.", ln))
            elif v and v[0] in "&*!%@`":
                out.append(issue("warn", f'"{current}" starts with a special YAML character',
                                 "Wrap the value in double quotes.", ln))
            fields[current] = {"value": v, "line": ln, "block": False}
        elif current and re.match(r"^\s+\S", raw):
            f = fields[current]
            f["value"] = (f["value"] + " " if f["value"] else "") + raw.strip()
        else:
            out.append(issue("error", "Line is not valid frontmatter",
                             f"Expected key: value, got: {raw.strip()[:60]}", ln))
    return fields, order, out, lines[end + 1:]


# ---------------------------------------------------------------- one skill
def check_skill(skill_md: Path, folder_name: str | None = None) -> dict:
    folder_name = folder_name or skill_md.parent.name
    rep = {"path": str(skill_md), "folder": folder_name, "name": None, "description": "", "issues": []}
    add = rep["issues"].append
    try:
        text = skill_md.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        add(issue("error", "SKILL.md is not valid UTF-8", "Re-save the file as UTF-8."))
        return rep
    if not text.strip():
        add(issue("error", "SKILL.md is empty", "Add frontmatter (name, description) and instructions."))
        return rep

    fields, order, fm_issues, body = parse_frontmatter(text)
    rep["issues"].extend(fm_issues)
    if fields is None:
        return rep

    # name
    name = fields.get("name", {}).get("value")
    if "name" not in fields:
        add(issue("warn", "No name field",
                  f"Claude Code falls back to the folder name, but the spec and claude.ai uploads require it. "
                  f"Add: name: {folder_name}"))
    elif not name:
        add(issue("error", "name is empty", "Use 1-64 lowercase letters, numbers and hyphens."))
    else:
        rep["name"] = name
        fix = re.sub(r"^-+|-+$", "", re.sub(r"[^a-z0-9]+", "-", name.lower()))
        if len(name) > 64:
            add(issue("error", "name is longer than 64 characters", f"It has {len(name)}."))
        if re.search(r"[A-Z]", name):
            add(issue("error", "name contains uppercase letters", f"Only a-z, 0-9 and hyphens. Try: {fix}"))
        elif re.search(r"[^a-z0-9-]", name):
            add(issue("error", "name contains characters that are not allowed",
                      f"Only a-z, 0-9 and hyphens (no spaces or underscores). Try: {fix}"))
        if name.startswith("-") or name.endswith("-") or "--" in name:
            add(issue("error", "name has a leading, trailing or double hyphen", f"Try: {fix}"))
        if re.search(r"anthropic|claude", name, re.I):
            add(issue("warn", "name contains a reserved word",
                      'Names with "anthropic" or "claude" can be rejected when uploaded through the Claude API.'))
        if folder_name and folder_name != name:
            add(issue("warn", "name does not match the folder name",
                      f'Folder is "{folder_name}", name is "{name}". The spec requires them to match; '
                      "a mismatch also makes /commands and logs confusing. Rename one."))

    # description
    desc_f = fields.get("description")
    desc = desc_f["value"] if desc_f else ""
    rep["description"] = desc
    wtu = fields.get("when_to_use", {}).get("value", "")
    if not desc_f:
        add(issue("error", "No description field",
                  "Required. Claude reads only name + description to decide when to load a skill, "
                  "so without it the skill never triggers on its own."))
    elif not desc:
        add(issue("error", "description is empty", "Say what the skill does and when to use it (1-1,024 characters)."))
    else:
        if len(desc) > 1024:
            add(issue("error", "description is longer than 1,024 characters",
                      f"It has {len(desc)}. Move details into the body.", desc_f["line"]))
        if re.search(r"<[^>]+>", desc):
            add(issue("warn", "description contains an XML/HTML tag", "Tags can be rejected by the Claude API."))
        if len(desc) < 50:
            add(issue("warn", f"description is very short ({len(desc)} characters)",
                      "It should say what the skill does AND when to use it, in the words people actually type.",
                      desc_f["line"]))
        if not wtu and not re.search(r"\bwhen\b|\bwhenever\b|\bif the user\b|\bfor requests?\b|\buse (?:this|it)\b|\buse (?:for|before|after|to)\b|\btrigger|\binvoke", desc, re.I):
            add(issue("warn", "description never says when to use the skill",
                      'Add a trigger sentence such as "Use when the user asks to ...". This is the most common '
                      "reason a skill loads fine but never runs.", desc_f["line"]))
        if re.match(r"^(this skill|a skill|skill (for|to|that))\b", desc, re.I):
            add(issue("info", "description opens with filler",
                      'Lead with the action ("Generates...", "Reviews...") so the important words come first.'))
        if re.search(r"\b(I|I'm|I'll|you can|me)\b", desc):
            add(issue("info", "description uses first or second person",
                      "Write in the third person (\"Formats SQL...\"); the text is injected into Claude's system prompt."))
        # Trigger phrase buried at the end of a long description: it is the part that decides
        # whether the skill gets picked, and long listings get cut, so it should come early.
        trig = re.search(r"\buse (?:this |it )?(?:skill )?when\b|\bwhen the user\b|\bwhenever\b|\bif the user\b", desc, re.I)
        if not wtu and trig and len(desc) > 300 and trig.start() > 250:
            add(issue("warn", f"Trigger phrase starts at character {trig.start()} of {len(desc)}",
                      'Move the "Use when ..." part into the first sentence or two. It is what decides whether '
                      "the skill gets picked, and long listings can be cut before the end.", desc_f["line"]))
        listed = len(desc) + len(wtu)
        if listed > LISTING_LIMIT:
            add(issue("warn", f"Listing text is {listed} characters; Claude Code cuts it at {LISTING_LIMIT}",
                      'A trigger phrase near the end may never be seen. Put "Use when ..." near the start.'))

    # keys that fail silently
    handled = set()
    for k in order:
        alt = k.replace("_", "-")
        if "_" in k and alt in HYPHEN_KEYS:
            handled.add(k)
            add(issue("warn", f'"{k}" is a typo for "{alt}"',
                      "Unknown keys are ignored without any error, so this setting does nothing.", fields[k]["line"]))
        if k in ("when-to-use", "whenToUse"):
            handled.add(k)
            add(issue("warn", f'"{k}" is a typo for "when_to_use"', "As written it is ignored.", fields[k]["line"]))
        if k in ("version", "author", "tags"):
            handled.add(k)
            add(issue("warn", f'"{k}" is not a skill field',
                      "Ignored by Claude Code and can make claude.ai uploads fail. Put it under metadata:.",
                      fields[k]["line"]))
    if re.match(r"^true$", fields.get("disable-model-invocation", {}).get("value", ""), re.I):
        add(issue("warn", "disable-model-invocation: true, so Claude never picks this skill up on its own",
                  f"It only runs when typed as /{name or folder_name}. Fine if intended, but it looks exactly like "
                  "\"not loading\" and is easy to inherit when copying another skill."))
    if re.match(r"^false$", fields.get("user-invocable", {}).get("value", ""), re.I):
        add(issue("info", "user-invocable: false hides the /command",
                  "Claude can still load it automatically; you just can't call it by name."))
    if "paths" in fields:
        add(issue("warn", "paths limits when this skill auto-loads",
                  "It only triggers while working on matching files and is invisible otherwise."))
    for k in order:
        if k not in SPEC_KEYS and k not in CLAUDE_CODE_KEYS and k not in handled:
            add(issue("info", f'Unknown field "{k}"', "Not in the Agent Skills spec or Claude Code docs; it is ignored."))

    # body
    body_text = "\n".join(body).strip()
    if not body_text:
        add(issue("warn", "The body is empty", "After the closing ---, write the steps Claude should follow."))
    if len(body) > 500:
        add(issue("warn", f"Body is {len(body)} lines",
                  "Keep SKILL.md under ~500 lines and move reference material into separate files."))
    m = re.search(r"(?:^|[\s\"'`(])((?:/Users/|/home/)[^\s\"'`)]+|[A-Za-z]:\\[^\s\"'`)]+)", body_text, re.M)
    if m:
        add(issue("warn", "Machine-specific path in the instructions",
                  f'"{m.group(1)[:60]}" breaks on other machines. Use ${{CLAUDE_SKILL_DIR}}/... for bundled files.'))
    if re.search(r"(api[_-]?key|secret|password|token)\s*[:=]\s*[\"']?[A-Za-z0-9_\-]{16,}", body_text, re.I):
        add(issue("error", "Possible credential in SKILL.md", "Anyone you share the skill with receives it. Remove it."))

    # referenced files that don't exist
    root = skill_md.parent
    seen = set()
    for ref in re.findall(r"(?<![\w/.$}])((?:scripts|references|assets|templates|examples)/[\w./-]+\.\w+)", body_text):
        ref = ref.rstrip(".,)")
        if ref in seen:
            continue
        seen.add(ref)
        if not (root / ref).exists():
            add(issue("warn", f"Referenced file is missing: {ref}",
                      "The instructions point to a file that is not in the skill folder."))
    for f in root.glob("scripts/*"):
        if f.suffix in (".sh", ".py") and f.is_file() and os.name != "nt" and not os.access(f, os.X_OK):
            first = f.read_text(errors="ignore")[:2]
            if first == "#!":
                add(issue("info", f"{f.relative_to(root)} is not executable",
                          f"Run: chmod +x {f.relative_to(root)} (or call it with python3/bash explicitly)."))
    return rep


# ---------------------------------------------------------------- discovery
def default_roots() -> list[tuple[str, Path]]:
    home = Path.home()
    roots = [("personal", home / ".claude" / "skills")]
    cwd = Path.cwd()
    for p in [cwd, *cwd.parents]:
        if (p / ".claude" / "skills").is_dir():
            roots.append(("project", p / ".claude" / "skills"))
            break
        if (p / ".git").exists():
            break
    plug = home / ".claude" / "plugins"
    if plug.is_dir():
        latest = {}  # cache/<marketplace>/<plugin>/<version>/skills -> keep newest version only
        for d in plug.rglob("skills"):
            if not d.is_dir() or ".git" in d.parts or "marketplaces" in d.relative_to(plug).parts:
                continue  # marketplaces/ holds the catalog clone, not the installed copy
            rel = d.relative_to(plug).parts
            if len(rel) >= 5 and rel[0] == "cache":
                key = rel[1:3]
                if key not in latest or d.parent.stat().st_mtime > latest[key].parent.stat().st_mtime:
                    latest[key] = d
            else:
                roots.append(("plugin", d))
        roots.extend(("plugin", d) for d in latest.values())
    return roots


def scan_root(kind: str, root: Path):
    """Yield (kind, folder, skill_md or None, problem) for every direct child folder."""
    if root.is_dir() and any(f.lower() == "skill.md" for f in (x.name for x in root.iterdir() if x.is_file())):
        # a single skill folder was given; compare the real name (macOS disks ignore case)
        real = next(x for x in root.iterdir() if x.is_file() and x.name.lower() == "skill.md")
        if real.name == "SKILL.md":
            yield kind, root, real, None
        else:
            yield kind, root, real, issue("error", f'File is named "{real.name}", not "SKILL.md"',
                                          "The name is case-sensitive. It may load on a Mac (case-insensitive disk) "
                                          "but is skipped on Linux, in CI and for teammates, without an error. "
                                          f"Rename it with: git mv {real.name} SKILL.md")
        return
    try:
        children = sorted(p for p in root.iterdir() if p.is_dir() and not p.name.startswith("."))
    except FileNotFoundError:
        return
    for d in children:
        exact = d / "SKILL.md"
        # Compare real directory entries: on macOS (case-insensitive APFS) exact.is_file()
        # is also true for skill.md, which then breaks on Linux or in CI.
        files = [f for f in d.iterdir() if f.is_file()]
        if any(f.name == "SKILL.md" for f in files):
            yield kind, d, exact, None
            continue
        wrong = [f for f in files if f.name.lower() == "skill.md"]
        if wrong:
            yield kind, d, wrong[0], issue("error", f'File is named "{wrong[0].name}", not "SKILL.md"',
                                           "The name is case-sensitive. It may load on a Mac (case-insensitive disk) "
                                           "but is skipped on Linux, in CI and for teammates, without an error. "
                                           f"Rename it with: git mv {wrong[0].name} SKILL.md")
            continue
        nested = [p for p in d.rglob("SKILL.md") if p.parent != d][:3]
        if nested:
            rel = ", ".join(str(p.relative_to(root)) for p in nested)
            yield kind, d, None, issue("error", "SKILL.md is nested too deep",
                                       f"Found {rel}. Each skill must be a direct child folder: "
                                       f"{root.name}/<skill-name>/SKILL.md. Move it up one level.")
        elif any(d.iterdir()):
            yield kind, d, None, issue("warn", "Folder has no SKILL.md",
                                       "It sits in a skills directory but will never load.")


# ---------------------------------------------------------------- overlap
def words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z0-9+#-]{2,}", text.lower()) if w not in STOP}


def overlaps(reports: list[dict], threshold: float = 0.45):
    out = []
    items = [(r, words(r["description"])) for r in reports if r["description"]]
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, wa = items[i]
            b, wb = items[j]
            if len(wa) < 4 or len(wb) < 4:
                continue
            score = len(wa & wb) / len(wa | wb)
            if score >= threshold:
                out.append({"a": a["name"] or a["folder"], "b": b["name"] or b["folder"], "score": round(score, 2),
                            "shared": sorted(wa & wb)[:12]})
    names = {}
    for r in reports:
        n = r["name"] or r["folder"]
        names.setdefault(n, []).append(r["path"])
    dups = {n: p for n, p in names.items() if len(p) > 1}
    return out, dups


# ---------------------------------------------------------------- output
ICON = {"error": "✗", "warn": "!", "info": "·", "ok": "✓"}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="*", help="skill folders or skills directories (default: all Claude Code locations)")
    ap.add_argument("--json", action="store_true", help="print JSON")
    ap.add_argument("--quiet", action="store_true", help="only show skills with errors or warnings")
    a = ap.parse_args()

    roots = [("given", Path(p).expanduser().resolve()) for p in a.paths] if a.paths else default_roots()
    reports = []
    for kind, root in roots:
        for k, folder, skill_md, problem in scan_root(kind, root):
            if skill_md is not None:
                rep = check_skill(skill_md, folder.name)
            else:
                rep = {"path": str(folder), "folder": folder.name, "name": None, "description": "", "issues": []}
            if problem:
                rep["issues"].insert(0, problem)
            rep["scope"] = k
            reports.append(rep)

    over, dups = overlaps(reports)
    summary = {
        "skills": len(reports),
        "errors": sum(1 for r in reports for i in r["issues"] if i["level"] == "error"),
        "warnings": sum(1 for r in reports for i in r["issues"] if i["level"] == "warn"),
        "roots": [f"{k}: {p}" for k, p in roots],
    }
    if a.json:
        print(json.dumps({"summary": summary, "skills": reports, "overlaps": over, "duplicate_names": dups}, indent=2))
        return 1 if summary["errors"] else 0

    if not reports:
        print("No skills found in:\n  " + "\n  ".join(summary["roots"]))
        return 0
    for r in reports:
        bad = [i for i in r["issues"] if i["level"] in ("error", "warn")]
        if a.quiet and not bad:
            continue
        status = "✗" if any(i["level"] == "error" for i in r["issues"]) else ("!" if bad else "✓")
        print(f"\n{status} {r['name'] or r['folder']}  [{r['scope']}]  {r['path']}")
        for i in r["issues"]:
            loc = f" (line {i['line']})" if i.get("line") else ""
            print(f"   {ICON[i['level']]} {i['title']}{loc}\n     {i['detail']}")
    if dups:
        print("\n✗ Duplicate skill names (only one of each will be used):")
        for n, ps in dups.items():
            print(f"   {n}: " + " | ".join(ps))
    if over:
        print("\n! Skills that may compete for the same requests:")
        for o in sorted(over, key=lambda x: -x["score"]):
            print(f"   {o['a']} <> {o['b']}  (overlap {o['score']}): {', '.join(o['shared'])}")
    print(f"\n{summary['skills']} skills checked · {summary['errors']} errors · {summary['warnings']} warnings")
    return 1 if summary["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
