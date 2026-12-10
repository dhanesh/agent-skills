# Review report format

`req_review.py check-report` checks a report against this format. Write the report in about 80%
ASD-STE100 Simplified Technical English: short sentences, common words and active voice. The
reader is a product manager or a business owner, not an engineer.

## Rules the checker enforces

- The report has the six `## ` sections of the template, and none is empty. Keep the template order; the checker accepts any order.
- `## Findings` holds one `### ` block per finding. Each block has the four field lines
  `- Where:`, `- Kind:`, `- Severity:` and `- Ask:`. A `- Why:` line is recommended.
- `Where` is a verbatim quote from the input in double quotes (8 characters or more), or
  `(missing)` for something the input does not say, or `(whole document)`. Whitespace,
  curly quotes and Markdown emphasis are ignored when the checker compares the quote with the
  input. Keep the quote on one line.
- `Kind` is one of the kinds below. `Severity` is `high`, `medium` or `low`.
- `## Questions for stakeholders` has at least one list item that asks a question.
- No line says that the requirements are complete, ready or valid, unless the same line
  negates it ("cannot tell whether ..."). A review of the text cannot show that.

## Kinds

| Kind | Use it when |
|---|---|
| `ambiguity` | Two readers could take the text to mean different things. Give both readings in Why. |
| `vague-term` | A word like "fast", "easy" or "secure" has no measure. |
| `missing-fit-criterion` | Nobody could test whether the requirement or goal is met. |
| `missing-failure-case` | The text says what happens when things go right, not when they go wrong or are misused. |
| `missing-nfr` | A quality category (performance, security, privacy, usability-accessibility, reliability, compatibility, operations, as the scanner names them) that matters here is not mentioned. |
| `conflict` | Two requirements cannot both hold. Quote one and name the other in Why. |
| `undefined-term` | A term, role or state is used but never defined. |
| `missing-stakeholder` | Someone who is affected, uses the output or can veto it is not named. |
| `scope` | What is in or out is unclear, or the solution could create a new problem. |
| `tbd` | The text leaves a decision open: a marker (TBD, TBC, TODO, "to be decided") or a hand-off ("Billing team to confirm ..."). |
| `missing-goal` | A requirement traces to no stated goal, or a goal has no requirement. |
| `volatility` | A requirement is likely to change, and the text does not say why or who decides. |

## Severity

- `high`: engineering would have to guess, and a wrong guess changes what gets built or its cost.
- `medium`: a test, an estimate or a support answer would have to guess.
- `low`: wording that a reader can fix without a stakeholder.

## Template

<!-- template:start -->
```markdown
# Requirements review: <title of the input>

## Summary
<3 to 5 sentences: what the input is, how many findings at each severity, the two or three
gaps that matter most.>

## What this review cannot tell you
<This review checks the text. It cannot tell whether the requirements match what the users
and stakeholders need. Name who has to confirm what.>

## Findings
### 1. <short title>
- Where: "<verbatim quote from the input>"
- Kind: <kind>
- Severity: <high|medium|low>
- Why: <one or two sentences: the consequence if nobody answers>
- Ask: <the question that closes the gap, addressed to whoever can answer it>

## Questions for stakeholders
- <Role>: <question?>

## Scenarios to play back
1. <a concrete example with names and numbers that the stakeholder can say is right or wrong>

## Checks run
- <the scan line counts, or "scan not run: no Python" and the manual sweeps you did>
```
<!-- template:end -->
