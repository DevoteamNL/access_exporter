#!/usr/bin/env python3
"""skill-doctor improve: benchmark one skill against similar published skills.

Reads a skill folder (its SKILL.md and files), runs SkillNest's safety pattern scan on it
locally, then looks up the most similar well-starred, non-high-risk skills in the free
SkillNest API (https://skillnest.dev/api/) and returns their trigger descriptions and
scan results, so the agent can show what stronger skills do differently.

Read-only. Standard library only. Network: one GET to skillnest.dev for the index plus
one per peer skill; with --offline (or no network) it still returns the local report.

Usage:
    python3 improve_skill.py PATH/TO/SKILL_FOLDER [--peers 5] [--offline] [--json]
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from safety_rules import scan_folder  # noqa: E402

API = "https://skillnest.dev/api/v1"
UA = {"User-Agent": "skill-doctor-improve/1.1 (+https://github.com/skillnest-dev/skill-doctor)"}
STOP = set("""a an and are as at be by can for from has have how i if in into is it its of on or
that the their them then this to use used uses using when whenever which with you your user users
skill skills claude code asks ask wants want help helps also any all more most like just make makes
new one other such than these those via what will don doesn isn won every same why file files tool tools
check project projects working personal work works task tasks get set run runs based using need needs""".split())


def frontmatter(text: str) -> tuple[dict, str]:
    text = text.lstrip("﻿")
    m = re.match(r"\s*---\n(.*?)\n---\n?(.*)", text.replace("\r\n", "\n"), re.S)
    if not m:
        return {}, text
    fm, cur = {}, None
    for line in m.group(1).split("\n"):
        km = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if km:
            cur = km.group(1)
            val = km.group(2).strip()
            fm[cur] = "" if val in (">", "|", ">-", "|-") else val.strip("\"'")
        elif cur and line.startswith((" ", "\t")):
            fm[cur] = (fm[cur] + " " + line.strip()).strip()
    return fm, m.group(2)


def tokens(text: str) -> set[str]:
    out = set()
    for w in re.findall(r"[a-z][a-z0-9+#.-]{1,}", (text or "").lower()):
        w = w.strip(".-")
        if len(w) > 2 and w not in STOP:
            out.add(w[:-1] if w.endswith("s") and not w.endswith("ss") and len(w) > 3 else w)
    return out


def get(url: str):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def describe_local(folder: Path) -> dict:
    md = next((p for p in (folder / "SKILL.md", folder / "skill.md") if p.exists()), None)
    if md is None:
        found = sorted(folder.rglob("SKILL.md"))
        if len(found) == 1:
            md, folder = found[0], found[0].parent
    if md is None:
        raise SystemExit(f"No SKILL.md found in {folder}")
    fm, body = frontmatter(md.read_text(encoding="utf-8", errors="replace"))
    desc = fm.get("description", "")
    files = [p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts]
    use_at = desc.lower().find("use when")
    return {
        "path": str(folder),
        "name": fm.get("name", folder.name),
        "description": desc,
        "description_chars": len(desc),
        "trigger_at_char": use_at if use_at >= 0 else None,
        "body_words": len(re.findall(r"\w+", body)),
        "sections": re.findall(r"^#{1,3}\s+(.+)$", body, re.M)[:30],
        "has_examples": bool(re.search(r"^#{1,3}\s+.*example|```", body, re.I | re.M)),
        "references": [f for f in files if f.startswith(("references/", "reference/", "docs/")) or (f.endswith(".md") and f not in ("SKILL.md", "README.md"))][:20],
        "scripts": [f for f in files if f.startswith(("scripts/", "bin/")) or f.endswith((".py", ".sh", ".js", ".ts"))][:20],
        "frontmatter_keys": sorted(fm),
    }, folder


def find_peers(local: dict, n: int) -> tuple[list[dict], dict | None, str | None]:
    try:
        index = get(f"{API}/index.json")["skills"]
    except Exception as e:  # offline, blocked or API down: still useful without peers
        return [], None, f"SkillNest API not reachable ({type(e).__name__}); peer comparison skipped."
    me = tokens(local["name"].replace("-", " ") + " " + local["description"])
    listed = next((s for s in index if s["slug"] == local["name"]), None)
    docs = [(s, tokens(s["name"].replace("-", " ") + " " + s["description"] + " " + " ".join(s.get("tags") or []))) for s in index]
    df: dict[str, int] = {}
    for _, t in docs:
        for w in t:
            df[w] = df.get(w, 0) + 1
    idf = lambda w: math.log((len(docs) + 1) / (df.get(w, 0) + 1))
    me_w = sum(idf(w) for w in me) or 1
    scored = []
    for s, theirs in docs:
        if s["slug"] == local["name"] or s.get("verdict") == "high":
            continue
        common = me & theirs
        if len(common) < 2 or max(idf(w) for w in common) < 3:
            continue
        sim = sum(idf(w) for w in common) / math.sqrt(me_w * (sum(idf(w) for w in theirs) or 1))
        scored.append((sim * (1 + 0.15 * math.log10((s.get("stars") or 0) + 10)), sorted(common, key=idf, reverse=True), s))
    scored.sort(key=lambda t: -t[0])
    peers = []
    for score, common, s in scored[:n]:
        try:
            full = get(f"{API}/skills/{s['slug']}.json")
        except Exception:
            full = {}
        saf = full.get("safety") or {"verdict": s.get("verdict")}
        peers.append({
            "slug": s["slug"], "name": s["name"], "stars": s.get("stars"), "category": s.get("category"),
            "shared_terms": common[:12],
            "trigger_description": full.get("trigger_description") or s["description"],
            "trigger_chars": len(full.get("trigger_description") or ""),
            "safety_verdict": saf.get("verdict"), "safety_flags": [f["label"] for f in saf.get("flags") or []],
            "includes_scripts": full.get("includes_scripts"), "license": full.get("license"),
            "repo_url": full.get("repo_url"), "page": f"https://skillnest.dev/skills/{s['slug']}/",
        })
    return peers, listed, None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("path")
    ap.add_argument("--peers", type=int, default=5)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--json", action="store_true", help="JSON output (default prints JSON too; kept for symmetry)")
    a = ap.parse_args()
    local, folder = describe_local(Path(a.path).expanduser())
    scan = scan_folder(folder)
    peers, listed, note = ([], None, "Offline mode: peer comparison skipped.") if a.offline else find_peers(local, max(1, min(a.peers, 10)))
    out = {
        "skill": local,
        "safety": {k: scan[k] for k in ("verdict", "has_code", "hooks", "mcp", "hosts", "findings", "files_scanned")},
        "skillnest_listing": ({"slug": listed["slug"], "verdict": listed.get("verdict"), "stars": listed.get("stars"),
                               "page": f"https://skillnest.dev/skills/{listed['slug']}/"} if listed else None),
        "peers": peers,
        "note": note,
    }
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
