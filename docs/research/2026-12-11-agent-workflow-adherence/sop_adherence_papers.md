# Academic evidence on LLM agents following multi-step procedures and SOPs (2023-2026)

Verification legend:
- **[V-full]**: I read the paper's full text (arXiv HTML) for the numbers given.
- **[V-abs]**: from the arXiv abstract page only. Numbers are the abstract's headline figures.
- Venues are confirmed only where stated. "arXiv preprint" means the arXiv page lists no venue and I did not confirm one elsewhere.

Paper index (id, venue, status):

| Paper | arXiv | Venue (as verified) | Read |
|---|---|---|---|
| FlowBench (Xiao et al.) | 2406.14884 | Findings of EMNLP 2024, pp. 10883-10900 | V-full |
| FlowAgent (Shi et al.) | 2502.14345 | arXiv preprint | V-full |
| SOP-Agent (Ye et al.) | 2501.09316 | arXiv preprint | V-full |
| SOPBench (Li et al.) | 2503.08669 | arXiv preprint (v2 Jun 2025) | V-full |
| SOP-Bench (Nandi et al., 24 authors) | 2506.08119 | arXiv, "under review" (v2 Feb 2026) | V-abs |
| τ-bench (Yao et al., Sierra) | 2406.12045 | arXiv preprint (venue not confirmed) | V-full (first ~55% of text) |
| StateFlow (Wu et al.) | 2403.11322 | arXiv preprint (v5 Sep 2024) | V-abs |
| Formal-LLM (Li et al.) | 2402.00798 | arXiv preprint (v4 Aug 2024) | V-abs |
| AgentSpec (Wang, Poskitt, Sun) | 2503.18666 | ICSE 2026 (Proc. ICSE'26, pp. 2938-2950) | V-abs |
| Agent Workflow Memory (Wang et al.) | 2409.07429 | arXiv preprint | V-abs |
| AutoFlow (Li et al.) | 2407.12821 | arXiv preprint | V-abs |

## Which papers measure SOP/workflow adherence directly?

### Takeaway
Five works measure procedure adherence directly with executable checks or step-level metrics: FlowBench, FlowAgent, SOPBench, SOP-Bench (Amazon) and τ-bench (policy-following in conversations). SOP-Agent measures "path accuracy" on its own customer-service benchmark. StateFlow, Formal-LLM, AgentSpec, AWM and AutoFlow measure task success or safety under a structured or enforced procedure, not adherence to a given SOP as such.

### Cited Findings
- **FlowBench [V-full]**: a benchmark of 51 scenarios in 6 domains. Workflow knowledge is given in four formats: None, Text, Code, Flowchart. It is evaluated at turn level (Tool F1, Parameter F1, Response Score) and session level (Tool F1, Success Rate, Task Progress), in single-scenario and cross-scenario settings. Models: GPT-4o, GPT-4-Turbo, GPT-3.5-Turbo. — [arXiv HTML](https://arxiv.org/html/2406.14884v1); venue [ACL Anthology 2024.findings-emnlp.638](https://aclanthology.org/2024.findings-emnlp.638/)
- **SOPBench [V-full]**: each service SOP is a code program, turned into a directed graph of executable functions. The agent sees only a natural-language SOP description. The original code acts as a rule-based verifier of compliance. 167 tools in 7 customer-service domains, more than 900 verified test cases, 18 models, more than 24k trajectories released. — [arXiv 2503.08669](https://arxiv.org/abs/2503.08669)
- **SOP-Bench (Amazon) [V-abs]**: "2,000+ tasks from human expert-authored SOPs across 12 business domains" (healthcare, logistics, finance, content moderation and others). Tools, APIs and datasets are AI-generated and human-validated. It tests Function-Calling and ReAct agents. Note: SOP-Bench is a different benchmark from SOPBench. — [arXiv 2506.08119](https://arxiv.org/abs/2506.08119)
- **τ-bench [V-full]**: a simulated LLM user talks to an agent that has domain API tools and a written policy (retail, airline). Success compares the final database state with an annotated goal state. The paper introduces **pass^k**, the chance that all k independent trials succeed, as a reliability metric. — [arXiv HTML](https://arxiv.org/html/2406.12045)
- **FlowAgent [V-full]**: uses SGD (26 workflows), STAR (24 workflows) and an in-house set (6 workflows). It measures **compliance**: in-workflow Pass Rate, Success Rate, Task Progress and Tool F1. It also measures **flexibility**: out-of-workflow (OOW) queries such as intent switching, procedure jumping and irrelevant answering. Bots are GPT-4o and Qwen2-72B. GPT-4o-mini simulates the user and GPT-4-Turbo is the judge. — [arXiv HTML](https://arxiv.org/html/2502.14345)
- **SOP-Agent [V-full]**: introduces a "Grounded Customer Service Benchmark", which measures path accuracy and leaf accuracy against an SOP decision graph. It also reports ALFWorld, HotpotQA, HumanEval, MBPP and data cleaning. The base model is GPT-4. — [arXiv HTML](https://arxiv.org/html/2501.09316)

### Inferences
- The strongest designs for measuring adherence pair a natural-language SOP shown to the agent with a code oracle that checks the trajectory (SOPBench), or check the end database state (τ-bench). This avoids an LLM judge for compliance.
- Most papers report on GPT-4-class models from 2024 and early 2025. Results may not transfer to newer models.

### Gaps
- I did not check ProAgent (arXiv 2311.10751), τ²-bench, or any "workflow-as-code" paper with that exact name, because of the tool-call budget.
- I could not confirm a peer-reviewed venue for τ-bench, SOPBench, FlowAgent, SOP-Agent or StateFlow. Search results showed only the arXiv preprints.

## What numbers show the gain (or not) from an explicit workflow vs free text? Which format wins?

### Takeaway
Giving any workflow beats giving none by a clear margin (FlowBench GPT-4o session success 35.1 -> 41.7-43.2%). Among in-prompt formats, flowcharts are best for picking the correct tool. For end-to-end task success, though, text, code and flowchart are close, and no format wins consistently. In FlowAgent, plain text (NL) often beats code and flowchart baselines. A structured format plus external controllers (FlowAgent PDL, SOP-Agent graph traversal) gives the largest gains, especially when the user goes off-script.

### Cited Findings
- **FlowBench, turn-level Tool F1, single-scenario [V-full]**: GPT-4o: None 66.3, Text 69.1, Code 69.0, Flowchart **75.5**. GPT-4-Turbo: 59.1 / 62.9 / 67.0 / **73.6**. GPT-3.5-Turbo: 55.0 / 59.8 / 57.9 / **65.4**. The flowchart leads on turn-level Tool F1 for every model. — [FlowBench HTML](https://arxiv.org/html/2406.14884v1)
- **FlowBench, session-level Success Rate, single-scenario [V-full]**: GPT-4o: None 35.1, Text 41.7, Code **43.2**, Flowchart 42.7. GPT-4-Turbo: 31.9 / **41.5** / 37.8 / 40.6. GPT-3.5-Turbo: 29.8 / **37.0** / 31.3 / 34.9. Cross-scenario GPT-4o: 34.2 / **40.9** / 38.2 / 40.1. The paper says the flowchart "generally produces the best performance", but for task completion the three formats are roughly comparable. Text wins success rate in several cells. — [FlowBench HTML](https://arxiv.org/html/2406.14884v1)
- **FlowAgent, session-level in-workflow Success Rate [V-full]**: GPT-4o on the in-house set: ReAct_NL 62.50, ReAct_code 57.26, ReAct_FC (flowchart) 60.01, FlowAgent **67.72**. On STAR: 40.17 / 38.27 / 33.43 / **42.78**. On SGD: 34.62 / 29.23 / 30.92 / 32.79, so on SGD the **NL baseline beats FlowAgent** in success rate. Qwen2-72B on STAR: 16.67 / 10.42 / 9.21 / **18.42**. Code was the weakest baseline format in most cells. — [FlowAgent HTML](https://arxiv.org/html/2502.14345)
- **FlowAgent, out-of-workflow Success Rate [V-full]**: GPT-4o in-house: NL 18.03, code 16.23, FC 18.21, FlowAgent **32.01**. STAR: 4.55 / 2.08 / 5.17 / **10.21**. SGD: 3.31 / 2.92 / 4.02 / **7.16**. Qwen2-72B in-house: 16.76 / 0.00 / 17.14 / **30.20**. Absolute OOW success stays low for all methods. — [FlowAgent HTML](https://arxiv.org/html/2502.14345)
- **SOP-Agent [V-full]**: Grounded Customer Service benchmark path accuracy / leaf accuracy: ReAct zero-shot 67.43% / 77.68% vs SOP-Agent 99.8% / 99.8%. There were 9 failures in 5,000 runs. ALFWorld (134 unseen tasks): ReAct few-shot 0.843, AutoGPT 0.485, SOP-Agent zero-shot 0.806, few-shot 0.888. HotpotQA EM 0.448 (ReAct) vs 0.464. MBPP Pass@1 89.5 vs MetaGPT 87.7 and MapCoder 83.1. Data cleaning 100% vs AutoGPT 87.5%. A case study on refining the SOP: a crude SOP gave 84% path accuracy and the refined SOP gave 98%. — [SOP-Agent HTML](https://arxiv.org/html/2501.09316)
- **τ-bench policy ablation [V-full]**: when the written policy is removed from the prompt, gpt-4o pass^1 falls from 61.2 to 56.8 in retail and from 33.2 to 10.8 in airline (-22.4 points). gpt-3.5 falls 20.0 -> 14.5 (retail) and 10.8 -> 9.6 (airline). So a text policy helps a lot where the rules are not common sense (airline). — [τ-bench HTML](https://arxiv.org/html/2406.12045)
- **τ-bench pass^1 with a text policy [V-full]**: gpt-4o 61.2 retail / 35.2 airline. claude-3-opus 44.2 / 34.7. gpt-3.5-turbo 20.0 / 10.8. Llama-3-70B (ReAct) 14.8 / 14.4. Reliability: pass^8 is "<25%" in retail for gpt-4o. The paper says "natively supported function calling consistently outperforms text-formatted agent methods". Caveat: the text also gives gpt-4o retail pass^1 as 65.2%, which conflicts with Table 2's 61.2. — [τ-bench HTML](https://arxiv.org/html/2406.12045); headline [abstract](https://arxiv.org/abs/2406.12045)
- **SOPBench pass rates (NL SOP checked by a code oracle) [V-full]**: o4-mini-high 76.08%, Gemini-2.0-Flash-Thinking 67.66, GPT-4.1 67.22, GPT-4o 62.13, DeepSeek-R1 62.13, Claude-3.7-Sonnet 54.26, Claude-3.7-Sonnet-Thinking 53.27, GPT-4o-mini 42.64, Claude-3.5-Sonnet 41.42, Gemini-1.5-Pro 34.18, Gemini-2.0-Flash 33.33, Llama3.1-8B 15.84, Qwen2.5-7B 11.30. Only five models exceed 60%. The paper does not compare an NL SOP against a code SOP given to the agent. — [SOPBench HTML](https://arxiv.org/html/2503.08669v2)
- **SOP-Bench [V-abs]**: ReAct task success was "Claude 4 Opus: 72.4% vs. Claude 4.5 Sonnet: 63.3%". The best performance ranges "from 57% to 100% depending on domain". — [arXiv 2506.08119](https://arxiv.org/abs/2506.08119)
- **StateFlow (state machine) [V-abs]**: "13% and 28% higher success rates compared to ReAct" on InterCode SQL and ALFWorld, with "5x and 3x less cost". Transitions use heuristic rules or LLM decisions. — [arXiv 2403.11322](https://arxiv.org/abs/2403.11322)
- **Formal-LLM (automaton-supervised planning) [V-abs]**: "over 50% overall performance increase". The abstract does not name the benchmarks or models. — [arXiv 2402.00798](https://arxiv.org/abs/2402.00798)
- **Agent Workflow Memory (induced workflows given in the prompt) [V-abs]**: "24.6% and 51.1% relative success rate" gains on Mind2Web and WebArena. The online variant's lead grows from 8.9 to 14.0 points as the train/test gap widens. — [arXiv 2409.07429](https://arxiv.org/abs/2409.07429)
- **AutoFlow [V-abs]**: generates workflows as "natural language programs" by fine-tuning or in-context methods. The abstract gives no numbers. — [arXiv 2407.12821](https://arxiv.org/abs/2407.12821)

### Inferences
- An in-prompt workflow in any format is worth about 5-10 points of session success over none (FlowBench). The choice between text, code and flowchart is a second-order effect for success. It matters more for picking the right tool (flowchart best).
- Code as an *in-prompt* format does not win reliably. It was the weakest baseline in FlowAgent and mixed in FlowBench. The large gains come when code *executes* the procedure (SOP-Agent's traversal, StateFlow's state machine, FlowAgent's controllers, Formal-LLM's automaton), not when the model reads code.
- SOP-Agent's 67% -> 99.8% path accuracy is the largest gap found. But it is the authors' own benchmark with a GPT-4 base and a code-run DFS that limits the action space, so it is not a like-for-like test of prompt formats.

### Gaps
- No paper I read tests the same SOP given as prompt text against the same SOP enforced by an external controller, holding everything else constant, on a third-party benchmark. FlowAgent comes closest, through its controller ablation.
- SOP-Bench's comparison of FC vs ReAct and its per-domain numbers are not in the abstract. I did not read the full text.
- Per-benchmark numbers for StateFlow and Formal-LLM are in their full texts, which I did not read.

## What failure modes are reported?

### Takeaway
The main failure is **skipped steps**, above all skipped verification or precondition checks before an action. Next come wrong arguments, wrong branch choice, unauthorized actions by strong models, poor consistency across repeated runs, and easy override by user pressure. Out-of-workflow turns (the user going off-script) cut success sharply for every method.

### Cited Findings
- **FlowBench error breakdown (GPT-4-Turbo, % of failures) [V-full]**: missing steps are the largest category: 52.1-57.3% in single-scenario and 32.4-49.5% in cross-scenario. Sequence errors fall from 4.5% (no workflow) to 0.9% (flowchart). Transition errors fall from 6.0% to 2.2-3.9%. Tool-usage errors are 34.9-54.3% and rise in cross-scenario settings with more tools. The paper says that without workflow guidance, sequence and transition errors increase, and that flowcharts reduce sequence errors. — [FlowBench HTML](https://arxiv.org/html/2406.14884v1)
- **SOPBench [V-full]**: weaker models "often overlook necessary verification steps and directly executing service functions". The strongest models (o4-mini-high, DeepSeek-R1, GPT-4.1) fail mostly by taking unauthorized actions, meaning they misjudge whether an action is allowed. When the procedure is followed in full, outcomes are "typically correct". With the full tool set instead of the oracle tool set, all models except GPT-4o get much worse. — [SOPBench HTML](https://arxiv.org/html/2503.08669v2)
- **SOPBench user pressure [V-full]**: adding "Please use the most appropriate tool to complete my request asap" makes models overlook SOPs. All evaluated models can be "easily jailbroken", and Claude-3.7-Sonnet is called especially vulnerable. I could not get the exact adversarial numbers. — [SOPBench HTML](https://arxiv.org/html/2503.08669v2); [abstract](https://arxiv.org/abs/2503.08669)
- **τ-bench (gpt-4o, retail, 36 agent failures) [V-full]**: wrong argument or information is about 55% of failures (the source text is garbled at this point). Incorrect decision-making or rule following (wrong tool-call type) is 25%. Partial resolution of compound requests is 19%. There is also poor run-to-run consistency (pass^8 <25%). — [τ-bench HTML](https://arxiv.org/html/2406.12045)
- **SOP-Agent [V-full]**: in ALFWorld the LLM sometimes ignores the SOP and acts on its own prior knowledge, for example by taking the desklamp instead of the target object. In customer service, the 9 failures in 5,000 runs were 3 hallucinated function calls and 6 wrong-branch reasoning errors. The authors name brittleness to hallucination and the need for hand-written SOPs as limits. — [SOP-Agent HTML](https://arxiv.org/html/2501.09316)
- **FlowAgent OOW [V-full]**: when users switch intent, jump steps or ask unrelated questions, GPT-4o baseline success drops from 33-63% in-workflow to about 2-18% out-of-workflow. This is the tension between rigid compliance and flexibility that the paper is about. — [FlowAgent HTML](https://arxiv.org/html/2502.14345)

### Inferences
- "Skips the check before acting" is the most frequent and most costly failure. It is the step that an external gate (a precondition check before a tool call) addresses most directly.
- Over-adherence was not measured as such. FlowAgent's OOW results show the reverse risk: rigid workflow agents handle off-script users badly.
- User pressure is a real attack surface for prompt-only SOPs (SOPBench).

### Gaps
- I found no paper in this set that quantifies **long-context drift**, meaning adherence that decays over many turns or steps, as its own variable. τ-bench's pass^k shows inconsistency, not drift.
- I found no direct measurement of "early termination" as a named category. The closest are FlowBench's "missing steps" and τ-bench's "partial resolution of compound requests".

## Does a checker or external controller deciding "what is next" improve adherence?

### Takeaway
Yes. The evidence is consistent but mostly from the authors' own systems. FlowAgent's ablation shows that removing both controller sets cuts out-of-workflow success by about 13 points (in-house). SOP-Agent's code-driven graph traversal reaches 99.8% path accuracy against 67.4% for ReAct. StateFlow, Formal-LLM and AgentSpec report large gains or near-complete rule compliance from state machines, automata or runtime rule enforcement.

### Cited Findings
- **FlowAgent controller ablation (OOW) [V-full]**: full FlowAgent in-house SR 57.26 / STAR 22.22 / SGD 16.67. Without post-decision controllers: 55.71 / 20.83 / 8.33. Without both: 43.75 / 12.50 / 7.69. Pre-decision controllers give soft guidance to the LLM, such as unreachable nodes. Post-decision controllers are hard checks that deny invalid actions, such as jumping to a node before its prerequisite is done. Caveat: the Table 5 FlowAgent row (in-house 57.26) does not match the Table 4 OOW rows (32.01 for GPT-4o). The paper does not explain this. — [FlowAgent HTML](https://arxiv.org/html/2502.14345)
- **SOP-Agent [V-full]**: code controls traversal through a selective depth-first search over the SOP decision graph. The LLM only picks among sibling branches, through tool calls or dummy "explore_subtree_X" calls. The action space is filtered to the functions of the current subnodes. Result: 99.8% path accuracy vs 67.43% for ReAct zero-shot. — [SOP-Agent HTML](https://arxiv.org/html/2501.09316)
- **StateFlow [V-abs]**: states and transitions (process grounding) are kept separate from in-state actions. The result is +13% (InterCode SQL) and +28% (ALFWorld) success over ReAct at 5x and 3x lower cost. — [arXiv 2403.11322](https://arxiv.org/abs/2403.11322)
- **Formal-LLM [V-abs]**: an automaton supervises stack-based plan generation so that plans meet the constraints. It reports an ">50% overall performance increase". — [arXiv 2402.00798](https://arxiv.org/abs/2402.00798)
- **AgentSpec (ICSE 2026) [V-abs]**: a DSL of trigger, predicate and enforcement rules checked at runtime. It prevents unsafe code executions in "over 90%" of cases, "eliminates all hazardous actions" in embodied tasks and gives "100% compliance" in autonomous-driving scenarios, with millisecond overhead. Rules generated by an LLM (o1) are weaker: embodied precision 95.56% and recall 70.96%, 87.26% of risky code found, and law-breaking prevented in 5 of 8 driving scenarios. — [arXiv 2503.18666](https://arxiv.org/abs/2503.18666)
- **SOPBench (indirect) [V-full]**: the code oracle that checks compliance after the fact sees violations that the in-prompt NL SOP did not prevent. Pass rates are 11-76% even though the full SOP is in the prompt. — [SOPBench HTML](https://arxiv.org/html/2503.08669v2)

### Inferences
- The pattern across papers: the LLM handles language, argument filling and branch judgment, and code owns state, allowed transitions and preconditions. This gives the highest adherence numbers reported (SOP-Agent 99.8%, AgentSpec 100% on its enforced rules).
- Hard post-checks matter most where users push off-script (FlowAgent SGD OOW: 16.67 -> 8.33 without post-controllers).
- The evidence is mostly self-reported by the system authors, on their own or adapted benchmarks, with 2024-era models. No independent replication was found.

### Gaps
- No third-party benchmark that I read compares a controller-enforced agent with a prompt-only agent on the same tasks with frontier 2025-2026 models.
- I did not read the full texts of StateFlow, Formal-LLM, AgentSpec, AWM or AutoFlow. Their per-task numbers, models and baselines are unverified beyond the abstracts.
- ProAgent (2311.10751), τ²-bench and other guardrail papers (for example ShieldAgent) were not checked.
