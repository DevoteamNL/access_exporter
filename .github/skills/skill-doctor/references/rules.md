# Checks performed by check_skills.py

Use this list to check a SKILL.md by hand when Python is not available.

## Will not load (errors)

- File is not named exactly `SKILL.md` (case-sensitive), or the skill folder is not a direct child of a `skills/` directory.
- Line 1 is not `---` (blank lines or a BOM before it), or the frontmatter has no closing `---`.
- Invalid YAML in the frontmatter: tabs, an unquoted value containing `: `, an unclosed quote, a duplicate key, or a line that is not `key: value`.
- No `description`, or it is empty or over 1,024 characters.
- `name` over 64 characters, or containing anything other than lowercase letters, digits and single hyphens.
- A credential (API key, token, password) written in the file.

## Loads but probably won't trigger, or a setting does nothing (warnings)

- The description never says when to use the skill ("Use when ...").
- The description is very short (under ~50 characters).
- description + when_to_use is over ~1,536 characters, so the end is cut from the listing.
- `disable-model-invocation: true`: only runs as a /command, never automatically.
- `paths:` set: only auto-loads while working on matching files.
- Typo'd keys that are silently ignored: `allowed_tools`, `disable_model_invocation`, `argument_hint`, `user_invocable`, `when-to-use`.
- Non-spec keys `version`, `author`, `tags` at the top level (move under `metadata:`).
- No `name` (falls back to the folder name) or `name` differs from the folder name.
- Two skills with the same name (only one is used) or with heavily overlapping descriptions (Claude may load the wrong one).
- Instructions reference `scripts/...`, `references/...` or `assets/...` files that don't exist.
- Machine-specific absolute paths (`/Users/...`, `C:\...`) in the instructions.
- Body empty, or SKILL.md over ~500 lines.
- A folder inside `skills/` that has no SKILL.md.
