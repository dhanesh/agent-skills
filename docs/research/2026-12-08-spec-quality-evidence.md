# Spec quality at elicitation time: what the evidence says

**How each claim was checked.** Every claim has one of three tags:
- **[C]**: I read it on the primary page or PDF in this session.
- **[S]**: it comes from a search-result summary of an abstract or a secondary source.
- **[R]**: it comes from my memory of the literature and I did not check it this session.

Treat [R] items as unverified until someone checks them. I give URLs only where I saw them.

---

## 1. Canonical quality attributes

**ISO/IEC/IEEE 29148:2018** *Systems and software engineering — Life cycle processes — Requirements engineering* [R]
- Characteristics of a single requirement: necessary, appropriate, unambiguous, complete, singular, feasible, verifiable, correct, conforming.
- Characteristics of a set of requirements: complete, consistent, feasible, comprehensible, able to be validated.
- The 2011 edition used a slightly different list (it included "implementation-free", "consistent" and "traceable" at the single-requirement level). Check the edition before you quote either list, because the two are easy to mix up.

**IEEE Std 830-1998** *Recommended Practice for SRS* [R]
- An SRS should be correct, unambiguous, complete, consistent, ranked for importance and/or stability, verifiable, modifiable and traceable.
- 29148 replaced it.

**Davis et al. 1993**, *Identifying and Measuring Quality in a Software Requirements Specification* (METRICS'93) [R]
- Defines 24 attributes, several with metrics. One example: the fraction of requirements that reviewers interpret the same way, as a measure of unambiguity.

**Wiegers & Beatty 2013**, *Software Requirements*, 3rd ed. [R]
- Practitioner checklists that broadly follow 830/29148.
- They stress that "complete" and "correct" can only be judged by stakeholders, not by reading the text.

**Robertson & Robertson**, *Mastering the Requirements Process* (Volere) [R]
- Every requirement carries a **fit criterion**: a measurable condition that shows whether a solution meets it.
- The template also records rationale, source, customer satisfaction/dissatisfaction ratings, and conflicts.

**Wake 2003**, "INVEST in Good Stories" (xp123.com) [R]
- Independent, Negotiable, Valuable, Estimable, Small, Testable.
- This is practitioner guidance, not an empirically validated standard.

**What the evidence supports most strongly.** The standards disagree on details. The empirical literature (section 2) only weights a few attributes directly:
1. **Completeness** of the set, which is the most frequent and most critical problem in practice.
2. **Correctness and validity**: the spec states what stakeholders actually need.
3. **Unambiguity**: ambiguity causes misinterpretation, but much of it is not visible to a single reader.
4. **Verifiability**: a fit criterion or test exists.

Singularity, conformity and modifiability are mostly unmeasured with respect to project outcomes. They are well-formedness properties.

---

## 2. Empirical evidence on requirement defects

**NaPiRE** (Méndez Fernández, Wagner, Kalinowski, Felderer et al., 2016, *Naming the Pain in Requirements Engineering: Contemporary Problems, Causes, and Effects in Practice*, Empirical Software Engineering)
- Source: https://arxiv.org/abs/1611.10288
- Survey of 228 companies in 10 countries; it ranks 21 problems [C].
- **Most frequent problem: incomplete requirements**, then communication flaws between the team and the customer, underspecified requirements, and moving targets [S].
- Moving targets rank first when judged by project failure [S].
- The top root causes are organisational and social, for example missing direct contact with the customer and language barriers. The authors say these causes do not point to a lack of templates [S].
- Companion paper: Méndez Fernández et al. 2018, IEEE Software, https://arxiv.org/abs/1710.04630 [S].

**Kalinowski, Felderer, Conte, Spínola et al. 2016**, *Preventing Incomplete/Hidden Requirements: Reflections on Survey Data from Austria and Brazil* (SWQD 2016, Springer LNBIP)
- Source: https://arxiv.org/abs/1612.00163 [C]
- Main reported causes: "missing qualification of RE team members, lack of experience, **missing domain knowledge, unclear business needs** and poor defined requirements" [C].
- This matters for elicitation design: the causes are knowledge and access gaps, not formatting gaps.

**Lutz 1993**, *Analyzing Software Requirements Errors in Safety-Critical, Embedded Systems* (RE'93) [R]
- Studied Voyager and Galileo safety-related faults.
- Most traced to misunderstood requirements and interfaces. Omissions and unanticipated environment or hardware behaviour dominated over coding faults.

**Cost of fixing defects later, and its critics**
- **Boehm 1981**, *Software Engineering Economics* [R]: the classic curve, in which a defect fixed in operation costs much more than one fixed during requirements.
- **Boehm & Basili 2001**, "Software Defect Reduction Top 10 List", IEEE Computer [R]: about 100x for large critical systems, but closer to 5x for small non-critical ones. The original authors already said the effect depends on context.
- **Menzies, Nichols, Shull & Layman 2017**, *Are Delayed Issues Harder to Resolve? Revisiting Cost-to-Fix of Defects throughout the Lifecycle*, EMSE 22(4)
  - Source: https://arxiv.org/abs/1609.04886 [S]
  - They found no consistent delayed-issue effect in 171 TSP projects (2006–2014).
  - Caveats: all projects used TSP, and effort was used as a proxy for cost.
- **Bossavit 2015**, *The Leprechauns of Software Engineering* [R]: traces the "100x" figure to thin and second-hand data.

**Conclusion.** "Requirements defects are the costliest" is contested as a universal multiplier. The NaPiRE evidence that **incompleteness and miscommunication are the most frequent and most failure-linked problems** is stronger and has been replicated across countries. That second finding is the one to build on.

---

## 3. Elicitation research

**Davis, Dieste, Hickey, Juristo & Moreno 2006**, *Effectiveness of Requirements Elicitation Techniques: Empirical Results Derived from a Systematic Review* (RE'06, DOI 10.1109/RE.2006.17) [S]
- Interviews, **preferably structured**, are among the most effective techniques.
- Card sorting, ranking and think-aloud performed worse.
- Analyst experience was not a significant factor.
- Intermediate representations, such as models built during elicitation, showed no significant benefit.
- The authors themselves warn that the underlying studies were rarely replicated.
- Dieste & Juristo later updated the review, and it supports the same conclusions [S].

**Tacit knowledge and ambiguity**
- **Ferrari, Spoletini & Gnesi 2016**, *Ambiguity and tacit knowledge in requirements elicitation interviews*, Requirements Engineering journal [S, and cited in LLMREI C].
  - Ambiguity that comes up in an interview is often a signal of tacit knowledge, so it is worth probing, not only removing.
- Ferrari et al. 2019, "Interview review": a second analyst listens to interview recordings to find latent ambiguities [R].
- **Laddering** (Rugg & McGeorge 1995) [R]: repeatedly asking "why is that important?" and "what kinds of X are there?" brings up goals and hierarchies. Knowledge-acquisition studies found it efficient for hierarchical knowledge. That evidence is mostly from outside software.
- **Sutcliffe & Sawyer 2013**, *Requirements Elicitation: Towards the Unknown Unknowns* (RE'13) [R]
  - Classifies knowledge as known knowns, known unknowns, unknown knowns (tacit) and unknown unknowns.
  - Argues that different techniques fit different classes: scenarios, prototypes and observation help with the tacit and unknown classes.
- **Gause & Weinberg 1989**, *Exploring Requirements: Quality Before Design* [R]
  - **Context-free questions** about the client, the process, the product, and meta-questions.
  - Examples: "Who is the client?", "What is a highly successful solution worth?", "What problems does this solve, and what problems could it create?", "Am I asking too many questions?", "Who else should I talk to?"
  - Also the "ambiguity poll" (stakeholders each estimate a number the requirement implies, to expose different readings) and attribute/constraint lists.
  - This is practitioner lore with no controlled evaluation that I know of.
- **Jobs-to-be-done** (Christensen et al. 2016 *Competing Against Luck*; Ulwick 2005 *What Customers Want*) [R]
  - Asks about the situation, the motivation and the desired outcome rather than features.
  - Evidence is case-based and from industry, not controlled RE studies.

---

## 4. Ambiguity and requirement smells

**Berry, Kamsties & Krieger 2003**, *From Contract Drafting to Software Specification: Linguistic Sources of Ambiguity* (the "ambiguity handbook") [R]
- A taxonomy: lexical, syntactic, semantic, pragmatic, plus language-error ambiguity.
- Key point: the most dangerous ambiguity is **unnoticed** ambiguity. Each reader picks one reading with confidence. So a single reviewer, human or tool, under-detects it, and ambiguity is often found only when two readers compare interpretations.

**Femmer, Méndez Fernández, Wagner & Eder 2017**, *Rapid Quality Assurance with Requirements Smells*, Journal of Systems and Software
- Source: https://arxiv.org/abs/1611.08847 [S]
- Lexical smell detection (vague terms, comparatives, superlatives, passive voice, loopholes, open-ended terms) achieved an **average precision of 59% at 82% recall**, with high variation.
- Practitioners judged many findings relevant.
- Smells are cheap indicators, not defects in themselves.

**EARS** (Mavin, Wilkinson, Harwood & Novak 2009, *Easy Approach to Requirements Syntax*, RE'09)
- Source: https://research.manchester.ac.uk/en/publications/easy-approach-to-requirements-syntax-ears/ [S]
- A single Rolls-Royce case study, run by the technique's own authors, on a small set of engine-control requirements.
- A secondary source (Terzakis 2013) quotes "a significant reduction in all eight problem types" [S].
- A 2024 Requirements Engineering journal comparison of template systems says there is no common benchmark for comparing them [S]: https://link.springer.com/article/10.1007/s00766-024-00427-0
- **Judgment:** EARS helps the structural form. Its evidence base is thin, and templates do not address completeness. One human study found completeness was the most common remaining issue in pattern-based requirements [S].

---

## 5. Validation techniques: what each finds

**Perspective-based reading (PBR)**
- Basili et al. 1996, *The Empirical Investigation of Perspective-Based Reading*, EMSE 1(2) [S, bibliographic only].
- Reviewers take a role (tester, designer, user) and produce an artefact from the spec: test cases, a design sketch, or usage scenarios.
- UMD summaries report that PBR was effective at team level on NASA documents [S].
- Replications are mixed. The benefit seems to come from **combining complementary perspectives** rather than from any single one [S, Maldonado et al. 2006].
- **Mechanism worth keeping:** you find omissions by trying to *use* the spec to build something, for example to write a test or a scenario.
- I could not locate the PBR meta-analysis (Ciolkowski). Its year and result are unverified.

**Obstacle analysis**
- van Lamsweerde & Letier 2000, *Handling Obstacles in Goal-Oriented Requirements Engineering*, IEEE TSE 26(10), https://webperso.info.ucl.ac.be/~avl/files/TSE-Obstacles.pdf [S]
- It systematically negates each goal ("what could prevent this?") and generates resolutions.
- It targets requirements that are "unrealistic, unachievable, or incomplete" because exceptional behaviour was not anticipated [S].
- Goal modelling with KAOS or i* (Yu 1997) [R] finds missing goals and why-links, and shows who depends on whom.
- Evidence is mostly from case studies by the method authors.

**Specification by example and BDD**
- Sources: Adzic 2011 *Specification by Example*; Wynne 2015 "Introducing Example Mapping" (Cucumber blog) [R].
- Concrete examples expose missing rules and boundary disagreements. Example mapping uses rules, examples and questions, and its stock of open questions is an explicit output.
- **Evidence:** Binamungu & Maro 2023, *Behaviour Driven Development: A Systematic Mapping Study*, JSS, https://arxiv.org/abs/2305.05567 [S]. It mapped 166 papers and found "minimal empirical evidence" and few quality metrics.
- So this is practitioner lore with plausible mechanisms.

**Prototyping and scenario walkthroughs** [R]
- Sutcliffe and others report that these are effective for tacit and UI requirements. Users react to something concrete better than they describe needs in the abstract.

---

## 6. Completeness: definitions and checks

Research separates **internal completeness** (no TBDs; every referenced term, state and input is defined) from **external completeness** (the spec covers all the stakeholders' real needs). Only internal completeness can be checked mechanically. External completeness needs a source of truth outside the document. [R; this framing appears in Zowghi & Gervasi 2003, *On the interplay between consistency, completeness, and correctness in requirements evolution*, IST.]

Checks:
- **Goal refinement completeness**: the subgoals together imply the parent goal (KAOS) [R].
- **Obstacle and negative-scenario coverage**: van Lamsweerde & Letier 2000 [S].
- **State and input coverage**: for each state × event, the behaviour is defined. This includes Heimdahl & Leveson 1996, *Completeness and Consistency in Hierarchical State-Based Requirements*, IEEE TSE [R], and the SCR tables of Heitmeyer [R].
- **CRUD/entity lifecycle matrices**: practitioner technique [R].
- **Boundary values and examples**: specification by example, from the testing literature [R].
- **NFR checklists**: ISO/IEC 25010:2011/2023 quality model [R]. These cover performance, security, usability, reliability, maintainability and compatibility. The Volere template has a similar NFR list.
- **Stakeholder coverage**: was every affected role consulted? This addresses the NaPiRE cause "missing direct contact with the customer" [S].

---

## 7. LLMs and agents (2023–2026)

**Agents rarely notice underspecification without help (strongest finding for this question)**
- Vijayvargiya, Zhou, Yerukola, Sap & Neubig 2025, *Interactive Agents to Overcome Underspecificity in Software Engineering* (Ambig-SWE), https://arxiv.org/abs/2502.13069 [C]
  - "Models default to non-interactive behavior unless explicitly prompted." Most models struggle to tell underspecified tasks from fully specified ones.
  - Best detection: Claude Sonnet 4, about 89% with strong encouragement.
  - Interaction raised resolve rates by up to 74%.
  - The gains came from **specific, actionable questions about behaviour and failure modes**. Vague questions, and questions the agent could answer from the code, added little.
- QuestBench 2025, https://arxiv.org/abs/2503.22674 [S]: models struggle to pick the *right* question even when they can solve the fully specified problem.
- ClarEval 2026, https://arxiv.org/abs/2603.00187 [S]: benchmarks the clarification skills of code agents.

**LLM interviewers**
- Korn, Gorsch & Vogelsang 2025, *LLMREI: Automating Requirements Elicitation Interviews with LLMs*, https://arxiv.org/abs/2507.02564 [C]
  - 33 interviews in which students role-played stakeholders.
  - Interviewer errors were similar to those of human interviewers.
  - Recall: fully elicited up to 60.9% of requirements, plus 12.8% partially, for **73.7% in total**. "Only captured a bit more than 70%."
  - Limits stated by the authors: no non-verbal cues, so it is "less suitable" for uncovering unspoken requirements. The students had no real stake in the system.
- OntoAgent 2026, https://arxiv.org/abs/2605.05828 [S]: an experience ontology guides the questions. Larger ontologies find more implicit requirements but make interviews longer. The paper cites ReqElicitGym results that free-form LLM chat often misses implicit requirements.
- *Requirements Elicitation Follow-Up Question Generation* 2025, https://arxiv.org/abs/2507.02858 [S]: GPT-4o follow-up questions judged against known interviewer-mistake types can support a human interviewer.

**LLM-generated requirements**
- Ronanki, Berger & Horkoff 2023, *Investigating ChatGPT's Potential to Assist in Requirements Elicitation Processes*, SEAA, https://arxiv.org/abs/2307.07381 [C]
  - Experts rated ChatGPT output highly on abstract, atomic, consistent, correct and understandable.
  - **No real stakeholders took part.** So the study tests the fluency of generation, not whether the output captures a particular user's need.

**LLM quality review**
- Lubos et al. 2024, *Leveraging LLMs for the Quality Assurance of Software Requirements*, RE'24 RE@Next!, https://arxiv.org/abs/2408.10886 [C for existence only; the abstract gives no model or numbers].
- A 2026 study, DESIGN conference via Cambridge Core [S]: on 246 JWST requirements with induced ambiguity, **adding project context substantially cut false positives** in LLM ambiguity detection.
- 2026 Springer RE journal paper, LLM-as-a-Judge for unambiguity, verifiability and singularity (29148), https://link.springer.com/article/10.1007/s00766-026-00462-z [S, findings not read].
- 2025, https://arxiv.org/abs/2501.04810 [S]: requirements smells in prompts affect LLM performance on downstream traceability tasks.

**Pattern.** LLMs are good at *form*: well-formed, atomic, fluent text, and smell-type checks. They are weak at *noticing what is missing* and at *deciding when to ask*. When they do ask, the value is in questions about specific behaviour and failure cases.

---

## (a) The quality attributes the evidence supports most

1. **External completeness**: the needs that matter, including hidden and tacit ones, are present. This is NaPiRE's top problem by frequency, and it is replicated.
2. **Validity**: the spec states what the stakeholder actually wants. The NaPiRE causes are communication and unclear business needs.
3. **Stability and change handling**: moving targets are the top problem by failure correlation, so record the rationale and the volatility of each requirement.
4. **Unambiguity across readers**: not only a lack of vague words.
5. **Verifiability**: fit criteria. Strong consensus in the standards, plausible mechanism, little direct outcome evidence.

---

## (b) Questions, validations and verifications tied to sources

**ASK (elicitation)**

| # | Question or action | Defect it targets | Source |
|---|---|---|---|
| A1 | Who else is affected, uses the output, or can veto this? Have we talked to them directly? | Missing stakeholders; incompleteness | NaPiRE causes [S]; Gause & Weinberg [R] |
| A2 | What business outcome is this for, and how will you know it worked? | Unclear business needs | Kalinowski 2016 [C]; JTBD [R] |
| A3 | Walk me through the last time you did this task. What went wrong? | Tacit and procedural knowledge | Sutcliffe & Sawyer 2013 [R]; Davis 2006 favours structured interviews [S] |
| A4 | Laddering: "Why does that matter?" and "What kinds of X are there?" | Missing goals and variants | Rugg & McGeorge 1995 [R] |
| A5 | When this fails or is misused, what should happen? What could prevent the goal? | Missing exceptional behaviour | van Lamsweerde & Letier 2000 [S]; Ambig-SWE: failure-mode questions drive gains [C] |
| A6 | Give one concrete example per rule, including the edge case where you would answer "it depends". | Boundary gaps; hidden rules | Adzic 2011; Wynne 2015 [R] |
| A7 | What problems could this solution *create*? What is out of scope? | Scope and side effects | Gause & Weinberg 1989 [R] |
| A8 | Which of these requirements is most likely to change, and why? | Moving targets | NaPiRE [S] |
| A9 | Run through the NFR categories (performance, security, usability, reliability, compatibility) and ask about each. | Missing NFRs | ISO 25010 [R]; LLMs are weak on NFRs [S] |
| A10 | Probe each ambiguity a stakeholder shows. Do not silently resolve it. | Tacit knowledge | Ferrari et al. 2016 [S] |

**VALIDATE (does it capture the real need?)**

| # | Action | Source |
|---|---|---|
| V1 | Play the spec back to the stakeholder as scenarios and examples, not as a list of "must" statements. Ask them to say where a scenario is wrong. | Spec by example [R]; scenario walkthroughs [R] |
| V2 | Ambiguity poll: two or more readers state independently what a requirement means, for example a number or an outcome. Compare. | Gause & Weinberg [R]; Berry et al. 2003 [R] |
| V3 | Perspective-based reading: a tester writes tests, a designer sketches a design, a user writes scenarios from the spec. Record where each gets stuck. | Basili 1996 [S] |
| V4 | Show a prototype or mock for UI and workflow needs. | Sutcliffe & Sawyer [R] |
| V5 | Trace each requirement to a stated goal or stakeholder, and each goal to at least one requirement. | KAOS/i* [R]; Volere rationale [R] |

**VERIFY (is it internally sound?)**

| # | Action | Source |
|---|---|---|
| F1 | Lexical smell scan (vague, comparative, loophole, passive terms) | Femmer 2017 [S] |
| F2 | Each requirement has a fit criterion or test | Robertson [R]; 29148 [R] |
| F3 | State × event and entity-lifecycle coverage; no undefined terms or TBDs | Heimdahl & Leveson 1996 [R] |
| F4 | Every goal has its obstacles listed, and each obstacle is resolved or accepted | van Lamsweerde & Letier 2000 [S] |
| F5 | Set consistency: no conflicting requirements | 29148 set characteristics [R] |

---

## (c) Who can check what

| Check | Mechanical | LLM reviewer (plausible) | Needs a human stakeholder |
|---|---|---|---|
| F1 smells, F2 fit criterion present, TBDs, undefined terms | Yes | Yes, with lower precision | No |
| F3 state/CRUD coverage | Yes, if the states and entities are listed explicitly | Can propose the missing cells | Confirms the intended behaviour |
| F4 obstacle generation | No | **Yes, generation is a good fit.** Prompt it per goal, because models do not volunteer this | Decides which obstacles are real and their resolutions |
| F5 consistency | Partly (duplicates, numeric conflicts) | Yes, for semantic conflicts | Resolves trade-offs |
| A9 NFR category sweep | Can check that a category was addressed | Can draft the questions | Answers them |
| A1–A8, A10 elicitation questions | No | Can *generate* the candidate questions. Ambig-SWE shows it must be pushed to ask, and that specific behaviour and failure questions work best [C] | **Must answer them.** LLMREI shows about 70% recall even with role-played humans [C] |
| V2 ambiguity poll | Can compare the answers | Can act as one of the "readers" and list alternative readings, which is better with project context [S] | The stakeholder chooses the reading |
| V3 PBR | No | Plausible: test-writer and user-scenario perspectives that try to *use* the spec. Not validated in a study I found [unverified] | Final check |
| V1, V4, V5 validity of intent | No | Can draft the scenarios and examples | **Required.** No study shows an LLM can judge whether a spec matches an absent user's need |

---

## (d) Where the evidence is weak or contested

**Replicated and fairly solid**
- NaPiRE: incompleteness and communication are the top problems, across many countries.
- Ambig-SWE: agents under-ask (one strong study, plus consistent benchmarks).

**Single study or unreplicated**
- Davis et al. 2006: the authors themselves note the lack of replication.
- EARS: one case study run by its own authors.
- Femmer smells: precision varied widely.
- LLMREI: role-played stakeholders.
- Ronanki 2023: no stakeholder involved.
- PBR: mixed replications.

**Contested**
- The cost-to-fix multipliers: Menzies 2017 and Bossavit 2015 against Boehm.
- Use "costly" for requirements defects with care. The defensible claim is that they are *frequent and linked to project failure*. It is not a fixed 100x.

**Practitioner lore with little controlled evidence**
- Gause & Weinberg context-free questions, INVEST, JTBD, example mapping and BDD (the 2023 mapping study confirms minimal evidence), CRUD matrices.

**Not verified this session**
- All items tagged [R], including the exact ISO 29148 lists, IEEE 830, Davis 1993, Lutz 1993, Boehm & Basili 2001, Zowghi & Gervasi 2003, Heimdahl & Leveson 1996, Sutcliffe & Sawyer 2013, and laddering.
- The PBR meta-analysis (Ciolkowski): year and results unknown.
- The model and results of Lubos et al. 2024.
- The findings of the 2026 Springer LLM-as-a-Judge paper.

**Gap**
- I found no study showing that an LLM can judge whether a spec matches a user's *actual* need without that user present.
- The evidence supports this division of work:
  - **LLM:** generates questions and finds smells, obstacles and coverage gaps.
  - **Human stakeholder:** answers the questions and confirms scenarios and examples.
  - **Mechanical checks:** enforce form.
