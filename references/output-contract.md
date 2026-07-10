# Output Contract

## Evidence Labels

Use the closest reliable locator from uploaded material: title, chapter, section, bookmark, or page only when confirmed. Label external authority as `教材外补充` or `指南补充`. Mark unresolved evidence as `需人工核验`.

## Choice Questions

Output each question as a machine-parseable `## QID` block. Preserve the stem and every option. Write `答案：字母. 选项原文`, then explain:

- the stem clue and tested judgment;
- the mechanism, definition, standard, or clinical logic supporting the answer;
- why every distractor fails or where it actually applies;
- the reverse-question logic when present;
- one concise memory line.

Use 2-4 short paragraphs for clean choice questions. Avoid encyclopedic expansion and repeated templates.

Add a machine-checkable `【选项分析】` section. Write one `A：...` style row for every option actually present in the ledger, including the correct option, and give a concrete reason rather than a generic distractor label.

## Non-Choice Questions

Preserve the original prompt, then provide a scoring-oriented reference answer, key points, source, explanation, exam-writing order, and common omissions. Do not force a memory line when the format makes it inappropriate; record that exception in QA configuration.

## High-Risk Questions

Expand and verify numerical thresholds, units, populations, drug doses, diagnostic standards, current guidelines, operations, imaging, and answer conflicts. Include the original answer, proposed correction, correction reason, and manual-review marker when a conflict is unresolved.

## Review Sections

After per-question work, add only useful review structures: question overview, question-to-knowledge mapping, high-frequency points, confusion comparisons, drug/procedure tables, and an exam-before-memory list. Keep table cells short.

## PDF And Docx

When requested, deliver verified Markdown plus the rendered artifact. Use a readable cover, contents when useful, page numbers, compact tables, and a manual-review section. Render and inspect representative pages. If rendering fails, preserve and deliver the latest verified Markdown and record the rendering error.
