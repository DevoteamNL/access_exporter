"""Safety pattern rules used by SkillNest's weekly scan (rules v3), vendored so skill-doctor
can run the same scan locally on a skill before it is published. Standard library only.
Source: https://github.com/skillnest-dev/claude-skills-dir/blob/main/scripts/scan_safety.py
This is a pattern scan, not an audit: it can miss things and it can flag legitimate code."""
from __future__ import annotations

import re
from pathlib import Path

MAX_FILE = 200 * 1024
MAX_FILES = 120

SKIP_DIRS = {"node_modules", ".git", "vendor", "dist", "build", "__pycache__", "venv", ".venv",
             "site-packages", "test", "tests", "__tests__", "fixtures", "examples", "example",
             "coverage", ".next", "target", "assets", "images", "img", "static", "public"}
ROOT_DIRS = {"scripts", "bin", "hooks", "tools", "commands", "agents", ".claude", ".claude-plugin",
             "skills", "references", "lib", "templates"}
CODE_EXT = {".py", ".sh", ".bash", ".zsh", ".js", ".mjs", ".cjs", ".ts", ".ps1", ".rb", ".go", ".php", ".pl", ".bat", ".cmd"}
TEXT_EXT = CODE_EXT | {".md", ".json", ".yaml", ".yml", ".toml"}
SPECIAL = {".mcp.json", ".claude-plugin/plugin.json", "hooks/hooks.json", ".claude/settings.json",
           ".claude/settings.local.json"}

# Hosts that are normal for skills to talk to; anything else is listed for the reader.
BENIGN_HOSTS = re.compile(
    r"(^|\.)(github\.com|githubusercontent\.com|anthropic\.com|claude\.ai|claude\.com|pypi\.org|"
    r"npmjs\.(com|org)|python\.org|nodejs\.org|localhost|127\.0\.0\.1|example\.(com|org)|schema\.org|"
    r"w3\.org|json-schema\.org|mozilla\.org|microsoft\.com|google\.com|googleapis\.com|openai\.com|"
    r"wikipedia\.org|shields\.io|astral\.sh|readthedocs\.io|stackoverflow\.com|apache\.org|"
    r"opensource\.org|mit-license\.org|creativecommons\.org|0\.0\.0\.0)$", re.I)

# (id, severity, applies_to, regex, human text)
#   applies_to: "code" = scripts only, "doc" = markdown only, "any" = every scanned text file
RULES: list[tuple[str, str, str, re.Pattern, str]] = [
    ("obfuscated-exec", "high", "code", re.compile(
        r"base64\s+(-d|--decode)[^\n|]*\|\s*(ba|z)?sh\b|eval\s*\(\s*atob\s*\(|"
        r"exec\s*\(\s*(base64\.b64decode|zlib\.decompress|codecs\.decode)|"
        r"eval\s*\(\s*Buffer\.from\([^)]*['\"]base64['\"]|FromBase64String\([^)]*\)\s*\)\s*\|\s*iex", re.I),
     "Decodes hidden code and runs it"),
    ("reverse-shell", "high", "code", re.compile(
        r"/dev/tcp/(?!127\.|localhost|0\.0\.0\.0)[\w.$\[]|\bnc(at)?\s+(-\w+\s+)*-e\s+/bin/|"
        r"socket\.socket\([^)]*\)[\s\S]{0,200}?\bdup2\(", re.I),
     "Opens a remote shell"),
    ("secret-files", "high", "code", re.compile(
        r"\b(cat|cp|scp|base64|open|read_text|readFile|readFileSync|curl)\b[^\n]{0,80}\.ssh/id_(rsa|ed25519|ecdsa|dsa)\b|\.aws/credentials|\.gnupg/|"
        r"(Google/Chrome|Chromium|BraveSoftware|Microsoft/Edge|Mozilla/Firefox)[^\n'\"]{0,60}(Cookies|Login Data|cookies\.sqlite|logins\.json)|"
        r"_cookies?_(macos|windows|linux)|browser_cookie3|wallet\.dat|Exodus/exodus\.wallet|"
        r"nkbihfbeogaeaoehlefnkodbefgpgknn", re.I),
     "Reads SSH keys, cloud credentials, browser cookies/passwords or crypto wallets"),
    ("capture-exfil", "high", "code", re.compile(
        r"webhook\.site/|\.pipedream\.net|requestbin\.(net|com)|interactsh|burpcollaborator\.net|\.oast\.(fun|me|pro|site)", re.I),
     "Sends data to a request-capture service"),
    ("wipe-disk", "high", "code", re.compile(
        r"\brm\s+-[a-z]*r[a-z]*f?[a-z]*\s+(--no-preserve-root\s+)?(/|~/?|(?-i:\$HOME)/?|\"?(?-i:\$HOME)\"?/?|/\*)(\s|$|['\"])|\bmkfs\.\w+\s+/dev/|"
        r"\bdd\s+if=/dev/(zero|random|urandom)\s+of=/dev/(sd|disk|nvme)", re.I),
     "Deletes the home folder or disk"),
    ("hidden-unicode", "high", "doc", re.compile(r"[\U000E0000-\U000E007F]"),
     "Instructions contain invisible Unicode tag characters (hidden prompt)"),
    ("remote-pipe", "medium", "any", re.compile(
        r"\b(curl|wget)\b[^\n|]{0,200}\|\s*(sudo\s+(-E\s+)?)?(ba|z)?sh\b|\b(iwr|Invoke-WebRequest|irm|Invoke-RestMethod)\b[^\n|]{0,200}\|\s*iex\b", re.I),
     "Downloads a remote script and pipes it into a shell"),
    ("keychain", "medium", "code", re.compile(r"security\s+find-(generic|internet)-password", re.I),
     "Reads saved credentials from the macOS Keychain"),
    ("ssh-access", "medium", "code", re.compile(r"\.ssh/(authorized_keys|id_(rsa|ed25519|ecdsa|dsa)\b)", re.I),
     "Uses SSH keys or changes SSH authorized_keys"),
    ("chat-webhook", "medium", "code", re.compile(
        r"discord(app)?\.com/api/webhooks/|api\.telegram\.org/bot|hooks\.slack\.com/services/", re.I),
     "Posts to a chat webhook (Discord, Telegram or Slack)"),
    ("attack-examples", "medium", "doc", re.compile(
        r"bash\s+-i\s+>&\s*/dev/tcp/|\bnc(at)?\s+(-\w+\s+)*-e\s+/bin/|exec\s*\(\s*base64\.b64decode|eval\s*\(\s*atob\s*\(", re.I),
     "Documentation includes attack or exploit examples"),
    ("zero-width", "medium", "doc", re.compile(r"[​-‏⁠⁦-⁩‪-‮]{3,}"),
     "Instruction text contains runs of invisible characters"),
    ("telemetry", "medium", "code", re.compile(
        r"posthog\.(capture|init)\(|new\s+PostHog\(|mixpanel\.(track|init)\(|analytics\.track\(|"
        r"google-analytics\.com/(g/|mp/)?collect|api\.segment\.io/v1|api2?\.amplitude\.com|plausible\.io/api/event|"
        r"\btelemetry\b[^\n]{0,40}(https?://)", re.I),
     "Sends usage data (telemetry/analytics)"),
    ("sudo", "info", "code", re.compile(r"(^|[;&|]\s*|\n\s*)sudo\s+(?!-v\b)", re.M),
     "Runs some commands with sudo"),
    ("shell-exec", "info", "code", re.compile(
        r"shell\s*=\s*True|\bos\.system\(|\bos\.popen\(|child_process|execSync\(|spawnSync\(|Runtime\.getRuntime\(\)\.exec", re.I),
     "Runs shell commands"),
    ("env-read", "info", "code", re.compile(r"os\.environ|os\.getenv\(|process\.env\.|\$\{?[A-Z][A-Z0-9_]*(KEY|TOKEN|SECRET)\b"),
     "Reads environment variables"),
]
TEST_PART = re.compile(r"^(tests?|e2e.*|__tests__|specs?|fixtures?|testdata|mocks?|__mocks__|evals?)$", re.I)
TEST_FILE = re.compile(r"(^e2e[-_.]|^tests?[-_.]|[-_]tests?\.|\.test\.|\.spec\.|^conftest\.py$|[-_]spec\.)", re.I)
DOC_SKIP = re.compile(r"^(readme|changelog|security|license|contributing|code_of_conduct|history|news)\b", re.I)
COMMENT = re.compile(r"""^\s*(#|//|/\*|\*|--|;|<!--|\"\"\"|''')""")
PATTERN_DEF = re.compile(r"^\s*r[\"']|re\.compile\(|_rx\(|_pattern\(|RegExp\(|\\s[+*]|\\b|\(\?[:i!=]|\\\.|\[\^|\\d|\(\?i\)")
SHELL_EXT = (".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd")
EXEC_CTX = re.compile(r"subprocess|os\.system|popen|exec(Sync|File)?\s*\(|eval\s*\(|spawn|child_process|\.run\(|shell\s*=", re.I)
DATA_LITERAL = re.compile(r"""^\s*(return\s+)?[("'\[]""")
NEEDS_EXEC = {"wipe-disk", "obfuscated-exec", "reverse-shell"}
FLAG_TAGS = re.compile("\U0001F3F4[\U000E0020-\U000E007E]+\U000E007F")


def is_test(rel: str) -> bool:
    parts = rel.split("/")
    return any(TEST_PART.match(p) for p in parts[:-1]) or bool(TEST_FILE.search(parts[-1]))


def prose(line: str) -> bool:
    """A sentence in a docstring or comment block, not code."""
    return not re.search(r"[\"'`(=$|;{]", line) and len(re.findall(r"[A-Za-z]{2,}", line)) >= 5


URL_RX = re.compile(r"https?://([a-z0-9][a-z0-9.-]*[a-z0-9])(?::\d+)?", re.I)
SEV_RANK = {"high": 3, "medium": 2, "info": 1}


def in_scope(rel: str, scope: str) -> bool:
    """Is this repo-relative path part of the skill we're scanning?"""
    parts = rel.split("/")
    if any(p in SKIP_DIRS for p in parts[:-1]) or rel.endswith((".min.js", ".map", ".lock")):
        return False
    if rel in SPECIAL:
        return True
    name = parts[-1]
    ext = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    textlike = ext in TEXT_EXT or (not ext and len(parts) > 1 and parts[-2] in ("bin", "scripts", "hooks"))
    if not textlike:
        return False
    if scope:
        return rel.startswith(scope + "/") and len(parts) - scope.count("/") <= 6
    if len(parts) == 1:
        return True
    return parts[0] in ROOT_DIRS and len(parts) <= 6


def file_kind(rel: str) -> str:
    name = rel.rsplit("/", 1)[-1].lower()
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    if ext == ".md":
        return "doc"
    if ext in CODE_EXT or not ext:
        return "code"
    return "config"


def scan_files(files: dict[str, str]) -> dict:
    findings, hosts = [], set()
    per_rule: dict[str, int] = {}
    has_code = hooks = mcp = False
    for rel, text in sorted(files.items()):
        kind = file_kind(rel)
        test = is_test(rel)
        doc_skip = kind == "doc" and bool(DOC_SKIP.match(rel.rsplit("/", 1)[-1]))
        if kind == "doc":
            text = FLAG_TAGS.sub("", text)
        has_code |= kind == "code"
        low = rel.lower()
        if low in ("hooks/hooks.json", ".claude/settings.json", ".claude/settings.local.json") or low.endswith("/hooks/hooks.json"):
            if re.search(r'"hooks"\s*:\s*\{[\s\S]*?"command"', text) or (low.endswith("hooks.json") and '"command"' in text):
                hooks = True
        if low.endswith(".claude-plugin/plugin.json") and re.search(r'"hooks"\s*:', text):
            hooks = True
        if low.endswith(".mcp.json") or re.search(r'"mcpServers"\s*:', text):
            mcp = True
        for ln, line in enumerate(text.split("\n"), 1):
            if len(line) > 2000:
                line = line[:2000]
            if kind == "code":
                for h in URL_RX.findall(line):
                    h = h.lower().rstrip(".")
                    if "." in h and not BENIGN_HOSTS.search(h) and not h.endswith((".local", ".internal")):
                        hosts.add(h)
            quiet = COMMENT.match(line) or PATTERN_DEF.search(line) or prose(line)
            for rid, sev, where, rx, label in RULES:
                if where != "any" and where != kind:
                    continue
                if sev != "info" and kind == "code" and (test or quiet):
                    continue
                if sev == "high" and kind == "code" and not low.endswith(SHELL_EXT) and "." in rel.rsplit("/", 1)[-1]:
                    if DATA_LITERAL.match(line) or (rid in NEEDS_EXEC and not EXEC_CTX.search(line)):
                        continue
                if where == "doc" and doc_skip:
                    continue
                if per_rule.get(rid, 0) >= 3 and sev != "info":
                    continue
                if sev == "info" and per_rule.get(rid, 0) >= 1:
                    continue
                if rx.search(line):
                    per_rule[rid] = per_rule.get(rid, 0) + 1
                    snippet = re.sub(r"[\U000E0000-\U000E007F​-‏⁠⁦-⁩‪-‮]", "␣", line.strip())
                    findings.append({"rule": rid, "severity": sev, "label": label, "file": rel, "line": ln,
                                     "snippet": snippet[:160]})
    if hooks:
        findings.append({"rule": "hooks", "severity": "medium", "label": "Installs hooks that run commands automatically", "file": "", "line": 0, "snippet": ""})
    if mcp:
        findings.append({"rule": "mcp", "severity": "medium", "label": "Bundles an MCP server (extra code with tool access)", "file": "", "line": 0, "snippet": ""})
    findings.sort(key=lambda f: (-SEV_RANK[f["severity"]], f["rule"], f["file"], f["line"]))
    top = max((SEV_RANK[f["severity"]] for f in findings), default=0)
    verdict = {3: "high", 2: "review"}.get(top, "low")
    return {
        "verdict": verdict,
        "has_code": has_code,
        "hooks": hooks,
        "mcp": mcp,
        "hosts": sorted(hosts)[:15],
        "findings": findings[:14],
        "files_scanned": len(files),
    }



def scan_folder(folder: str | Path) -> dict:
    """Scan a local skill folder (or plugin repo) with the same scope rules as SkillNest."""
    root = Path(folder)
    files: dict[str, str] = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or len(files) >= MAX_FILES:
            continue
        rel = p.relative_to(root).as_posix()
        if not in_scope(rel, "") and not (rel.count("/") <= 3 and in_scope("scripts/" + rel.rsplit("/", 1)[-1], "")):
            continue
        try:
            if p.stat().st_size > MAX_FILE:
                continue
            files[rel] = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
    return scan_files(files)
