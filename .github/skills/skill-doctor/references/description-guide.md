# Writing a description that triggers

Claude Code shows Claude only each skill's `name` and `description` (plus `when_to_use`, if set) at the start of a session. Claude decides to load a skill by matching the user's request against that text. Everything else in SKILL.md is invisible until the skill is loaded, so the description has to carry the trigger on its own.

## The shape

```
<What it does, verb first, concrete objects>. Use when <the user's own words, several variants>. [Not for <neighboring task>.]
```

## Rules

1. **Start with a verb and name concrete things.** "Generates pytest unit tests for Python modules" beats "A helpful testing assistant".
2. **Say when, in the user's words.** List the phrases people actually type: "write tests", "add unit tests", "improve coverage", "test this function". Include file extensions (`.pdf`, `.xlsx`), tool names and common misspellings or abbreviations.
3. **Front-load the trigger.** Claude Code truncates long listing text (around 1,536 characters for description + when_to_use). Keep the "Use when" part within the first ~300 characters.
4. **Third person.** The text is injected into the system prompt. "Formats SQL", not "I format SQL" or "You can use this to format SQL".
5. **Disambiguate neighbors.** If another installed skill covers similar requests, add a short "Not for ..." clause pointing to the difference (e.g. "Not for end-to-end browser tests").
6. **No angle-bracket tags, no unquoted `: `.** Wrap the whole value in double quotes if it contains a colon followed by a space.
7. **Stay under 1,024 characters.** Usually 200-500 is enough.

## Examples

Weak:
> Helps with documents.

Strong:
> Creates and edits Word documents (.docx): headings, tables, tracked changes and comments. Use when the user asks for a Word file, a .docx, a report or letter to download, or to edit an attached .docx. Not for PDFs or Google Docs.

Weak:
> A comprehensive toolkit providing utilities for advanced data transformation.

Strong:
> Cleans and reshapes tabular data with pandas: removes duplicates, fixes types, merges and pivots CSV or Excel files. Use when the user asks to clean, merge, dedupe, pivot or reformat a CSV, spreadsheet or dataframe.

Weak (never triggers, only says what it is):
> React component generator with TypeScript support.

Strong:
> Generates React components in TypeScript with props types, tests and a Storybook story. Use when the user asks to create, scaffold or add a React component, a .tsx component or a UI widget.

## Checklist before saving

- [ ] First words are a verb.
- [ ] Contains "Use when" (or equivalent) followed by real user phrases.
- [ ] Names file types, frameworks or tools the skill works with.
- [ ] Third person, no "I"/"you".
- [ ] No overlap left unexplained with another installed skill.
- [ ] Under 1,024 characters; trigger in the first ~300.
