# Review checklist and its evidence

The checks come from the research summary in this repository,
`docs/research/2026-12-08-spec-quality-evidence.md`. The source tags are the ones used there:
[S] the source was read, [C] the claim was checked in a secondary source, [R] a well-known
reference that was not checked in that session. Treat [R] items as practice, not proof.

## What the evidence says, in short

- Incomplete requirements and poor communication are the most frequent requirements problems
  in industry, across many countries (NaPiRE surveys) [S].
- Requirements that keep moving are the problem most linked to project failure (NaPiRE) [S].
- Coding agents ask too few questions. Questions about specific behaviour and about failure
  cases help the most (Ambig-SWE) [C].
- LLMs are good at form: smells, atomic wording, fluent text. They are weak at noticing what
  is missing and at deciding when to ask [S].
- Project context cuts the false positives of LLM ambiguity detection a lot (2026 JWST
  study) [S]. So read the whole input, and any context the user gives, before you flag.
- No study shows that an LLM can judge whether a spec matches the need of a user who is not
  there. So the review finds gaps and writes questions. The stakeholders answer them.
- The "fixing a requirements defect late costs 100 times more" figure is contested
  (Menzies 2017, Bossavit 2015). Do not quote it. The defensible claim is that requirements
  defects are frequent and linked to failed projects.

## Sweeps (do every one)

| # | Sweep | Finding kind | Source |
|---|---|---|---|
| S1 | Is there a business goal with a measure and a date? Does each requirement trace to a goal? | `missing-goal`, `missing-fit-criterion` | Kalinowski 2016 [C]; KAOS/Volere rationale [R] |
| S2 | Who else is affected, uses the output or can veto it? Is each one named? | `missing-stakeholder` | NaPiRE causes [S]; Gause & Weinberg [R] |
| S3 | For each goal: what could stop it? What happens on failure, misuse, abuse, timeout, an empty or a duplicate input? | `missing-failure-case` | van Lamsweerde & Letier 2000 [S]; Ambig-SWE [C] |
| S4 | For each rule: one concrete example, and the edge case where the answer is "it depends". | `ambiguity` | Adzic 2011; Wynne 2015 [R] |
| S5 | The quality categories, as the scanner names them: performance, security, privacy, usability-accessibility, reliability, compatibility, operations. Which matter here and are not mentioned? | `missing-nfr` | ISO 25010 [R]; LLMs weak on NFRs [S] |
| S6 | For each requirement: could a tester write a test from it? | `missing-fit-criterion`, `vague-term` | Robertson [R]; ISO 29148 [R] |
| S7 | Two readers: write down two different readings of each unclear sentence. Do not pick one yourself. | `ambiguity` | Ferrari et al. 2016 [S]; Berry et al. 2003 [R] |
| S8 | Terms, roles and states: is each one defined? For each thing the feature stores, what creates, changes and deletes it? | `undefined-term` | Heimdahl & Leveson 1996 [R] |
| S9 | Do two requirements conflict (numbers, rules, priorities)? | `conflict` | ISO 29148 set characteristics [R] |
| S10 | What is out of scope? What problems could this solution create? | `scope` | Gause & Weinberg 1989 [R] |
| S11 | Which requirements are most likely to change, and who decides? | `volatility` | NaPiRE [S] |
| S12 | Open decisions: TBD, TBC, TODO, "to be decided", "X to confirm", "pending approval", and any decision the text hands to someone else without an answer. | `tbd` | (mechanical, partly) |

`req_review.py scan` does S12 and the word-level part of S5 and S6 (vague, comparative,
loophole, open-ended and weak-obligation words). The other sweeps need you.

## Who can check what

| Check | The scanner | You (the agent) | The stakeholder |
|---|---|---|---|
| Smells, TBD markers, keywords per quality category | Yes | Yes, with lower precision | No |
| Missing failure cases and obstacles (S3) | No | Yes: generation is a good fit. Do it per goal, because models do not volunteer it | Decides which obstacles are real |
| Conflicts (S9) | No | Yes, for meaning | Resolves the trade-off |
| Elicitation questions (S1, S2, S4, S10, S11) | No | Writes them | **Answers them** |
| Alternative readings (S7) | No | Lists them | Chooses the reading |
| Does the spec match the real need? | No | No | **Required** |

## Play-back scenarios

The research favours playing the spec back as concrete examples, not as a list of rules
(specification by example, scenario walk-throughs) [R]. Write each scenario with names and
numbers, so that a stakeholder can say "no, that is wrong" in one breath. Build them from the
high-severity findings first.
