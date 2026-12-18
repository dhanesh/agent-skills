# Lifecycle map: AI-DLC stages to factory skills and workflow steps (2026-12-11)

Source: awslabs/aidlc-workflows, `README.md` and `docs/guide/04-phases-and-stages.md`, read on
2026-12-11. AI-DLC has 5 phases and 33 stages. Each stage is ALWAYS or CONDITIONAL. The guide
says "Stages run one at a time, in order". This factory derives a DAG instead (R24).

ISO/IEC/IEEE 12207 and the individual NIST SSDF practice names had no readable source
(the ISO page returned 403; the SSDF PDF text was compressed). They are not used. Add them
only from a source that someone has read.

Tags: `[decision]` out of scope by choice; `[open]` a gap the factory should close.
Repo stage = the stage column of the README table "Which skills cover which stage".

| AI-DLC stage | Kind | Repo stage | Covered by (skill / workflow step) |
|---|---|---|---|
| 0.1 Workspace Scaffold | ALWAYS | Requirements / spec | step work-branch; `workflow.py init` |
| 0.2 Workspace Detection | ALWAYS | Test / verify | verifier-installer `detect_stack.py` (step verify-loop) |
| 0.3 State Initialization | ALWAYS | Requirements / spec | `workflow.py init` |
| 1.1 Intent Capture & Framing | ALWAYS | Idea validation | idea-validation; spec-first-planning elicitation (step spec) |
| 1.2 Market Research | CONDITIONAL | Idea validation | idea-validation (desk research never passes a critical assumption) |
| 1.3 Feasibility & Constraints | CONDITIONAL | Idea validation | idea-validation; spec constraints |
| 1.4 Scope Definition | ALWAYS | Requirements / spec | spec Goals and Non-goals (step lint) |
| 1.5 Team Formation | CONDITIONAL | - | [decision] a one-person factory |
| 1.6 Rough Mockups | CONDITIONAL | - | [open] no mockup skill |
| 1.7 Approval & Handoff | ALWAYS | Idea validation | idea-validation `handoff` (the human's go) |
| 2.1 Reverse Engineering | CONDITIONAL | Test / verify | test-safety-net characterization tests (step safety-net); feynman-walkthrough |
| 2.2 Practices Discovery | CONDITIONAL | Test / verify | agent-ready-rails; verifier-installer |
| 2.3 Requirements Analysis | ALWAYS | Requirements / spec | spec-first-planning; requirements-review (steps spec, lint) |
| 2.4 User Stories | CONDITIONAL | Requirements / spec | requirements-review |
| 2.5 Refined Mockups | CONDITIONAL | - | [open] no mockup skill |
| 2.6 Domain Design | CONDITIONAL | Design / plan | spec `## Ontology` section |
| 2.7 Units Generation | ALWAYS | Design / plan | `spec_to_tasks.py` (step plan) |
| 2.8 Contract Design | CONDITIONAL | Test / verify | verification-skill-forge feature `## Contract` (step verify-skill) |
| 2.9 Delivery Planning | ALWAYS | Design / plan | `--waves`, gate-plan, grant (steps gate-plan, grant) |
| 3.1 Functional Design | CONDITIONAL | Design / plan | spec Solution options |
| 3.2 NFR Requirements | CONDITIONAL | Design / plan | spec constraints T, S, O |
| 3.3 NFR Design | CONDITIONAL | - | [open] no NFR design step |
| 3.4 Infrastructure Design | CONDITIONAL | Release / deploy | release-conductor recipe (partial) |
| 3.5 Code Generation | ALWAYS | Build / execute | factory-conductor executors (step conductor) |
| 3.6 Build and Test | ALWAYS | Test / verify | verify-loop; conductor verify, evidence gate, integration (steps conductor, finish) |
| 3.7 CI Pipeline | CONDITIONAL | Test / verify | verifier-installer CI rail, in its own human-merged PR |
| 4.1 Deployment Pipeline | CONDITIONAL | Release / deploy | release-conductor recipe |
| 4.2 Environment Provisioning | CONDITIONAL | - | [decision] infrastructure stays human |
| 4.3 Deployment Execution | CONDITIONAL | Release / deploy | release-conductor stage and deploy |
| 4.4 Observability Setup | CONDITIONAL | Operate / incident | incident-watch probes (partial) |
| 4.5 Incident Response | CONDITIONAL | Operate / incident | incident-watch |
| 4.6 Performance Validation | CONDITIONAL | - | [open] no performance step |
| 4.7 Feedback & Optimization | CONDITIONAL | Operate → planning | ops-intake; growth-review |

Every ALWAYS stage has a skill or a step. The open gaps are mockups (1.6, 2.5), NFR design
(3.3) and performance validation (4.6).
