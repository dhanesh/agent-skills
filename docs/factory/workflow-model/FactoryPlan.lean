/-
  Constraint and backward-reasoning check of the factory workflow templates (iteration 15).

  Each step is a contract: the facts it needs (pre), makes (post) and destroys (del), taken
  from the step contracts in docs/research/2026-12-11-agent-workflow-adherence/ and from the
  refusal trace (refusal_trace.md). A template is valid when every step finds its pre facts,
  in order, and the goal facts hold at the end. Every theorem is decided by the Lean kernel
  (`decide`) over the whole finite model.

  Each precondition is tagged in a comment:
    [T] a shipped tool enforces it (the cited refusal or ASK reason);
    [S] this spec adds it as policy.
  A necessity result that rests only on [S] preconditions restates the policy; it is not
  evidence for the policy. The policy's evidence is the research, cited per step.

  What this proves: properties of the CONTRACT MODEL, not of the tools.
-/

inductive Fact where
  -- environment
  | gitignored | skillsCurrent | freshSubagents | humanStart | humanEnd | runBranchFree
  | noCiChange
  -- feature delivery
  | onWorkBranch | specWritten | specLinted | testLoop | regressionNet | planEnv
  | suiteInPlan | verifySkillExists | verifySkillLive | featuresMapped | planGated
  | securityBaseline | grantWritten | pushGranted | onPatternBranch | basePushed
  | grantCovered | runInit | newFeaturesProven | tasksEvidenced | regressionsCaught
  | netWaived | loopWaived | deliverPrOpen | mergedDefault | securityInPlan | securityChecked | integrationGreen | runResult | prOpen | merged
  -- release and after
  | recipeCommitted | cleanDefault | releasePrepped | releasePrMerged | staged
  | deployed | verifiedInProd | probed | itemResolved
deriving DecidableEq, Repr

inductive StepId where
  | workBranch | spec | lint | verifyLoop | verifyLoopCI | safetyNet | plan | planNoSuite
  | verifySkill | verifySkillOld | gatePlan | secBaseline | grant | push | conductor
  | security | finish | merge | waiveNet | waiveLoop | planLoopWaived | deliver | mergeDefault
  | prep | releaseMerge | stage | deploy | verifyProd | probe | intakeSync
deriving DecidableEq, Repr

structure Step where
  id    : StepId
  human : Bool
  pre   : List Fact
  post  : List Fact
  del   : List Fact := []
deriving Repr

open Fact StepId

def st (i : StepId) (h : Bool) (pre post : List Fact) (del : List Fact := []) : Step :=
  ⟨i, h, pre, post, del⟩

/-! ## Step contracts -/

/- spec-first-planning step 6: work on a branch such as factory/work, never the default
   branch [T: check-grant ASK default-branch/detached]; switching BEFORE the first commit is
   [S]: the pre-grant steps commit (gate-plan reads the feature map at HEAD). -/
def sWorkBranch : Step := st workBranch false [] [onWorkBranch]
-- elicitation needs the human [T: the skill's upfront round].
def sSpec : Step := st spec true [humanStart] [specWritten]
-- spec_lint.py --unattended; STALE installed skills FAIL [T: write_grant REFUSED stale].
def sLint : Step := st lint false [specWritten, skillsCurrent] [specLinted]
/- verifier-installer, test rail only: detect_stack.py `test` rail present, not a
   placeholder, and it exits 0. It commits a Makefile/script [S: on the work branch].
   The CI rail is NOT installed here: it is advisory and goes in its own human-merged PR. -/
def sVerifyLoop : Step := st verifyLoop false [onWorkBranch, humanStart] [testLoop]
/- The same step if it also installs the CI workflow: any CI file in the branch diff makes
   every later push and PR ask [T: check-grant ASK ci-config]. -/
def sVerifyLoopCI : Step := st verifyLoopCI false [onWorkBranch, humanStart] [testLoop] [noCiChange]
/- test-safety-net: characterization tests for the modules the plan will touch, each proven
   RED then GREEN, committed [T: confirmation or check-grant local_reversible]. -/
def sSafetyNet : Step := st safetyNet false [onWorkBranch, specLinted, testLoop, humanStart] [regressionNet]
/- The posture audit is a plan verify command ({skill_dir:security-posture-audit}); finish
   re-runs every verify command at integration BEFORE it pushes [T: conductor finish], so the
   audit cannot be skipped by running finish early. The baseline comes first [S]. -/
/- spec_to_tasks.py --envelope. factory-conductor runs ONLY the plan's verify commands, in
   each task and at integration [T: conductor.py verify/finish]. So the net catches a
   regression only when every task's verify includes the loop's test command [S]. -/
def sPlan : Step := st plan false [specLinted, testLoop, securityBaseline] [planEnv, suiteInPlan, securityInPlan]
def sPlanNoSuite : Step := st planNoSuite false [specLinted] [planEnv]
/- verification-skill-forge: exists, lint PASS, driven live once (forge MUST NOT hand over
   an unrun skill) [T: forge lint], plan features have committed map files [T: gate-plan
   reads the map at --base HEAD]. New features are NOT proven before the build. -/
def sVerifySkill : Step := st verifySkill false [planEnv, onWorkBranch] [verifySkillExists, featuresMapped]
/- The verify skill must exist and map the plan's features; the conductor's verifier drives it
   live (B's verify-tally said `proven: no` and its evidence gate still passed). -/
-- The I5 rule: plan features already proven. Only the conductor makes newFeaturesProven.
def sVerifySkillOld : Step := st verifySkillOld false [planEnv, onWorkBranch, newFeaturesProven] [verifySkillExists, verifySkillLive, featuresMapped]
-- forge gate-plan [T: FAIL on unmapped features; a plan with no verification PASSES, so
-- the verify-skill step is a separate gate [S]].
def sGatePlan : Step := st gatePlan false [planEnv, verifySkillExists, featuresMapped] [planGated]
/- security-posture-audit --format json, captured as the baseline BEFORE the grant, so a
   finding that predates the run is seen while the human is present [S]. -/
def sSecBaseline : Step := st secBaseline false [humanStart, onWorkBranch] [securityBaseline]
/- write_grant.py: the human's yes and name [T: REFUSED --accepted-by]; the spec closed
   [T: REFUSED not decision-closed]; the plan fresh [T: REFUSED stale]; .skill-contract
   ignored [T: check-grant ASK tracked]. Its answers must grant push_branch and open_pr,
   or finish stops at ASK [T: check-grant ASK gate-ask]. Its branch_pattern covers the
   work branch [T: ASK branch]. -/
def sGrant : Step := st grant true [planGated, specLinted, gitignored, humanStart, onWorkBranch, securityBaseline] [grantWritten, pushGranted, onPatternBranch] [humanStart]
/- Push the base branch, then check-grant --subject <plan> exits 0 [T: conductor
   precondition 3; check-grant ASK ci-config for push_branch]. -/
def sPush : Step := st push false [grantWritten, onPatternBranch, pushGranted, noCiChange] [basePushed, grantCovered]
/- factory-conductor init and loop [T: preconditions 1-3; run branch must not exist; fresh,
   distinct owner/reviewer/verifier ids]. Evidence gate on proves the new features [T]. -/
def sConductor : Step := st conductor false [planEnv, grantCovered, onPatternBranch, basePushed, verifySkillExists, featuresMapped, freshSubagents, runBranchFree] [runInit, newFeaturesProven, tasksEvidenced, verifySkillLive]
/- The regression property is not a separate step: it holds when the run verified with the
   suite in the plan over a net. Modelled as a second contract of the conductor step. -/
def sConductorNet : Step := st conductor false [runInit, suiteInPlan, regressionNet] [regressionsCaught]
-- posture audit on the run branch head: NEW high findings against the baseline [S].
def sSecurity : Step := st security false [runInit, tasksEvidenced, securityBaseline] [securityChecked]
/- conductor finish: integration re-run, run-result, push, PR [T: GATE ASK push_branch /
   open_pr; ASK ci-config]. -/
def sFinish : Step := st finish false [runInit, tasksEvidenced, securityInPlan, pushGranted, noCiChange] [integrationGreen, runResult, prOpen, securityChecked]
-- merge is never grantable [T: check-grant classes].
def sMerge : Step := st merge true [prOpen, humanEnd] [merged]
/- The run PR targets the work branch (conductor init takes the current branch as base [T]),
   so the pre-grant commits and the run reach the default branch only through a second PR. -/
def sDeliver : Step := st deliver false [merged, humanEnd, basePushed] [deliverPrOpen]
def sMergeDefault : Step := st mergeDefault true [deliverPrOpen, humanEnd] [mergedDefault]

-- release-conductor (preconditions 1-4), incident-watch, ops-intake.
def sPrep : Step := st prep true [mergedDefault, recipeCommitted, cleanDefault, verifySkillLive, humanEnd] [releasePrepped]
def sReleaseMerge : Step := st releaseMerge true [releasePrepped, humanEnd] [releasePrMerged]
def sStage : Step := st stage false [releasePrMerged, freshSubagents] [staged]
def sDeploy : Step := st deploy true [staged, humanEnd] [deployed]
def sVerifyProd : Step := st verifyProd false [deployed] [verifiedInProd]
def sProbe : Step := st probe false [deployed] [probed]
def sIntakeSync : Step := st intakeSync false [verifiedInProd] [itemResolved]

/- A human waiver of the net (R19): a human step, so it can only come before the grant, which
   destroys humanStart. It records netWaived; it never fakes regressionNet [S]. -/
def sWaiveNet : Step := st waiveNet true [humanStart, onWorkBranch] [netWaived]
-- A loop waiver also waives the net and the plan's test-command check (R19).
def sWaiveLoop : Step := st waiveLoop true [humanStart, onWorkBranch] [loopWaived, netWaived]
def sPlanLoopWaived : Step := st planLoopWaived false [specLinted, loopWaived, securityBaseline]
  [planEnv, securityInPlan]

/-! ## Semantics -/

def run (avail : List Fact) : List Step → Option (List Fact)
  | []      => some avail
  | s :: ss =>
    if s.pre.all (fun f => avail.contains f)
    then run ((avail.filter (fun f => !s.del.contains f)) ++ s.post) ss
    else none

def reaches (env goal : List Fact) (tmpl : List Step) : Bool :=
  match run env tmpl with
  | some fs => goal.all (fun f => fs.contains f)
  | none    => false

/-- After the grant, the only human step is the merge. -/
def noHumanAfterGrant : Bool → List Step → Bool
  | _, []       => true
  | seen, s :: ss =>
    (!(seen && s.human) || s.id == merge || s.id == mergeDefault) && noHumanAfterGrant (seen || s.id == grant) ss

def envBare : List Fact :=
  [gitignored, skillsCurrent, freshSubagents, humanStart, humanEnd, runBranchFree, noCiChange,
   recipeCommitted, cleanDefault]

def envReady : List Fact := envBare ++ [testLoop, regressionNet]

def deliveryGoal : List Fact :=
  [mergedDefault, tasksEvidenced, newFeaturesProven, regressionsCaught, integrationGreen, specLinted,
   planGated, securityChecked, runResult, verifySkillLive]

/-- The goal of a run whose net a human waived: regressionsCaught is replaced by the waiver. -/
def waivedGoal : List Fact :=
  [mergedDefault, tasksEvidenced, newFeaturesProven, netWaived, integrationGreen, specLinted,
   planGated, securityChecked, runResult, verifySkillLive]

/-! ## Templates -/

/-- Iteration 9: baseline before the plan; the audit runs inside finish's integration. -/
def featureUnattended : List Step :=
  [sWorkBranch, sSpec, sLint, sVerifyLoop, sSafetyNet, sSecBaseline, sPlan, sVerifySkill,
   sGatePlan, sGrant, sPush, sConductor, sConductorNet, sFinish, sMerge, sDeliver, sMergeDefault]

/-- Iteration 6 (committed 32522ee): loop and net after the plan, branch after the grant. -/
def templateI6 : List Step :=
  [sSpec, sLint, sPlanNoSuite, sVerifyLoop, sSafetyNet, sVerifySkill, sGatePlan, sGrant, sPush,
   sConductor, sConductorNet, sSecurity, sFinish, sMerge]

/-- Iteration 5: verify skill demands proven features. -/
def templateI5 : List Step :=
  [sWorkBranch, sSpec, sLint, sVerifyLoop, sSafetyNet, sSecBaseline, sPlan, sVerifySkillOld,
   sGatePlan, sGrant, sPush, sConductor, sConductorNet, sFinish, sMerge]

def releaseTemplate : List Step :=
  [sPrep, sReleaseMerge, sStage, sDeploy, sVerifyProd, sProbe, sIntakeSync]

/-! ## Theorems -/

theorem feature_valid : reaches envBare deliveryGoal featureUnattended = true := by decide

theorem feature_unattended_shape : noHumanAfterGrant false featureUnattended = true := by decide

/-- In a bare repo every one of the 17 contracts is needed. (For verifyLoop, safetyNet and
    secBaseline the need rests on [S] goal facts; see the header.) -/
theorem feature_every_step_needed :
    ∀ i : Fin 17, reaches envBare deliveryGoal (featureUnattended.eraseIdx i) = false := by
  decide

theorem templateI6_invalid : reaches envBare deliveryGoal templateI6 = false := by decide

theorem templateI5_invalid : reaches envBare deliveryGoal templateI5 = false := by decide

/-- Not vacuous: the I5 template runs up to its verify-skill step, and fails there. -/
theorem templateI5_fails_at_verify_skill :
    (run envBare (templateI5.take 7)).isSome = true ∧
    (run envBare (templateI5.take 8)).isSome = false := by decide

/-- A net that the plan never runs catches nothing. -/
theorem net_needs_suite_in_plan :
    reaches envReady deliveryGoal
      [sWorkBranch, sSpec, sLint, sSecBaseline, sPlanNoSuite, sVerifySkill, sGatePlan, sGrant,
       sPush, sConductor, sConductorNet, sFinish, sMerge, sDeliver, sMergeDefault] = false := by decide

/-- The CI rail on the run's own branch makes the unattended pushes ask. -/
theorem ci_rail_blocks_unattended :
    reaches envBare deliveryGoal
      [sWorkBranch, sSpec, sLint, sVerifyLoopCI, sSafetyNet, sSecBaseline, sPlan, sVerifySkill,
       sGatePlan, sGrant, sPush, sConductor, sConductorNet, sFinish, sMerge, sDeliver, sMergeDefault] = false := by decide

/-- A ready repo needs neither the loop step nor the net step. -/
theorem ready_repo_skips_loop_and_net :
    reaches envReady deliveryGoal
      [sWorkBranch, sSpec, sLint, sSecBaseline, sPlan, sVerifySkill, sGatePlan, sGrant, sPush,
       sConductor, sConductorNet, sFinish, sMerge, sDeliver, sMergeDefault] = true := by decide

/-- The grant ends the human's presence: a step that needs the human cannot follow it.
    Here the safety net (it writes tests and asks the human first) is moved after the grant. -/
theorem human_gone_after_grant :
    reaches envBare deliveryGoal
      [sWorkBranch, sSpec, sLint, sVerifyLoop, sSecBaseline, sPlan, sVerifySkill, sGatePlan,
       sGrant, sSafetyNet, sPush, sConductor, sConductorNet, sFinish, sMerge, sDeliver, sMergeDefault] = false := by
  decide

theorem no_fresh_agents_stop :
    reaches (envBare.erase freshSubagents) deliveryGoal featureUnattended = false := by decide

theorem stale_skills_stop :
    reaches (envBare.erase skillsCurrent) deliveryGoal featureUnattended = false := by decide

theorem not_ignored_stop :
    reaches (envBare.erase gitignored) deliveryGoal featureUnattended = false := by decide

/-- A run branch left from an earlier run blocks conductor init. -/
theorem run_branch_taken_stop :
    reaches (envBare.erase runBranchFree) deliveryGoal featureUnattended = false := by decide

/-- A CI change already on the branch blocks the unattended pushes. -/
theorem ci_change_present_stop :
    reaches (envBare.erase noCiChange) deliveryGoal featureUnattended = false := by decide

theorem end_to_end_valid :
    reaches envBare [verifiedInProd, itemResolved, probed, regressionsCaught]
      (featureUnattended ++ releaseTemplate) = true := by decide

theorem release_every_step_needed :
    ∀ i : Fin 7, reaches envBare [verifiedInProd, itemResolved, probed]
      (featureUnattended ++ releaseTemplate.eraseIdx i) = false := by decide

theorem release_needs_human :
    noHumanAfterGrant false (featureUnattended ++ releaseTemplate) = false := by decide

/-- With a human waiver before the grant, the run reaches the waived goal without a net. -/
theorem waived_run_valid :
    reaches envBare waivedGoal
      [sWorkBranch, sSpec, sLint, sVerifyLoop, sWaiveNet, sSecBaseline, sPlan, sVerifySkill,
       sGatePlan, sGrant, sPush, sConductor, sFinish, sMerge, sDeliver, sMergeDefault] = true := by decide

/-- A waiver after the grant is impossible: the grant ended the human's presence. -/
theorem waiver_after_grant_invalid :
    reaches envBare waivedGoal
      [sWorkBranch, sSpec, sLint, sVerifyLoop, sSecBaseline, sPlan, sVerifySkill, sGatePlan,
       sGrant, sWaiveNet, sPush, sConductor, sFinish, sMerge, sDeliver, sMergeDefault] = false := by decide

/-- A waived run never claims the full goal: regressions were not caught. -/
theorem waived_run_not_full_goal :
    reaches envBare deliveryGoal
      [sWorkBranch, sSpec, sLint, sVerifyLoop, sWaiveNet, sSecBaseline, sPlan, sVerifySkill,
       sGatePlan, sGrant, sPush, sConductor, sFinish, sMerge, sDeliver, sMergeDefault] = false := by decide

/-- Without the deliver PR, the change never reaches the default branch. -/
theorem run_pr_alone_not_delivered :
    reaches envBare deliveryGoal (featureUnattended.take 15) = false := by decide

/-- A human loop waiver before the grant reaches the loop-waived goal. -/
theorem loop_waived_run_valid :
    reaches envBare waivedGoal
      [sWorkBranch, sSpec, sLint, sWaiveLoop, sSecBaseline, sPlanLoopWaived, sVerifySkill,
       sGatePlan, sGrant, sPush, sConductor, sFinish, sMerge, sDeliver, sMergeDefault]
      = true := by decide
