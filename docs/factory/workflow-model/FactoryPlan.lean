/-
  Constraint and backward-reasoning check of the factory workflow templates.

  Each step is a contract: the facts it needs (pre) and the facts it makes (post), taken
  from the step contracts in docs/research/2026-12-11-agent-workflow-adherence/. A template
  is valid when every step finds its pre facts made by the environment or an earlier step,
  and the goal facts hold at the end. Every theorem below is decided by the Lean kernel
  (`decide`), so it is checked over the whole finite model, not over samples.

  What this proves: properties of the CONTRACT MODEL. If a contract here is wrong, the
  proof is about the wrong thing; each contract cites its source in the research notes.
-/

inductive Fact where
  -- environment
  | gitignored | skillsCurrent | freshSubagents | humanStart | humanEnd
  -- feature delivery
  | specWritten | specLinted | planEnv | verifySkillExists | verifySkillLive
  | featuresMapped | planGated | grantWritten | onPatternBranch | basePushed
  | grantCovered | runInit | newFeaturesProven | tasksEvidenced | integrationGreen
  | runResult | prOpen | merged
  -- regression safety and pre-PR checks
  | verifyLoop | regressionNet | securityChecked
  -- release and after
  | recipeCommitted | cleanDefault | releasePrepped | releasePrMerged | staged
  | deployed | verifiedInProd | probed | itemResolved
deriving DecidableEq, Repr

inductive StepId where
  | spec | lint | plan | verifySkill | verifySkillOld | gatePlan | grant | branch
  | conductor | finish | merge | installer | safetyNet | security
  | prep | releaseMerge | stage | deploy | verifyProd | probe | intakeSync
deriving DecidableEq, Repr

structure Step where
  id    : StepId
  human : Bool
  pre   : List Fact
  post  : List Fact
deriving Repr

open Fact StepId

/-! ## Step contracts (source: step_contracts_group1..4.md, placement_map.md) -/

-- spec-first-planning: elicitation needs the human (upfront round).
def sSpec : Step := ⟨spec, true, [humanStart], [specWritten]⟩
-- spec_lint.py --unattended: STALE installed skills FAIL under --unattended.
def sLint : Step := ⟨lint, false, [specWritten, skillsCurrent], [specLinted]⟩
-- spec_to_tasks.py --envelope; plan check-envelope.
def sPlan : Step := ⟨plan, false, [specLinted], [planEnv]⟩
/- verification-skill-forge: the skill exists, its lint passes, it was driven live at least
   once (forge MUST NOT hand over an unrun skill), and the plan's features have committed
   map entries (gate-plan reads the map at --base HEAD). New features are NOT proven yet. -/
def sVerifySkill : Step := ⟨verifySkill, false, [planEnv],
  [verifySkillExists, verifySkillLive, featuresMapped]⟩
/- The rule written at iteration I5: every plan feature already `proven:`. A proven marker
   is set only after a live drive on the commit that has the feature, so for a new feature
   only the conductor's evidence step can make it. -/
def sVerifySkillOld : Step := ⟨verifySkillOld, false, [planEnv, newFeaturesProven],
  [verifySkillExists, verifySkillLive, featuresMapped]⟩
-- forge gate-plan: reads the plan and the committed feature map. (A plan with no
-- verification block also passes gate-plan, which is why verifySkill is its own gate.)
def sGatePlan : Step := ⟨gatePlan, false, [planEnv, verifySkillExists, featuresMapped],
  [planGated]⟩
-- write_grant.py: the human's explicit yes and name; .skill-contract must be ignored.
def sGrant : Step := ⟨grant, true, [planGated, gitignored, humanStart], [grantWritten]⟩
/- factory-conductor precondition 3 and spec-first-planning step 6: be on a branch that
   matches branch_pattern (check-grant covers no default branch), push the base branch;
   only then does check-grant --subject <plan> exit 0. -/
def sBranch : Step := ⟨branch, false, [grantWritten],
  [onPatternBranch, basePushed, grantCovered]⟩
/- verifier-installer: a format/build/test/CI loop exists (detect_stack.py `missing` empty
   and the verify entrypoint exits 0). It writes repo files, so before the grant it needs
   the human's confirmation (after the grant: check-grant local_reversible). -/
def sInstaller : Step := ⟨installer, false, [humanStart], [verifyLoop]⟩
/- test-safety-net: characterization tests pin the CURRENT behaviour of the modules the plan
   touches (each proven RED then GREEN), so a regression in old code fails the conductor's
   verify and integration runs. Needs the loop, and the plan's where paths to aim at. -/
def sSafetyNet : Step := ⟨safetyNet, false, [planEnv, verifyLoop, humanStart], [regressionNet]⟩
/- security-posture-audit --fail-on high on the merged run branch, before finish pushes:
   read-only, offline, deterministic, so it can run unattended. -/
def sSecurity : Step := ⟨security, false, [runInit, tasksEvidenced], [securityChecked]⟩
/- factory-conductor: needs the plan, a covering grant, the branch, the pushed base, a live
   verify skill, and a harness that gives fresh, distinct executor/reviewer/verifier ids.
   Its evidence gate proves the new features on the commits it merges. -/
def sConductor : Step := ⟨conductor, false,
  [planEnv, grantCovered, onPatternBranch, basePushed, verifySkillLive, featuresMapped,
   freshSubagents, verifyLoop, regressionNet],
  [runInit, newFeaturesProven, tasksEvidenced]⟩
-- conductor finish: integration re-run, run-result, push, PR.
def sFinish : Step := ⟨finish, false, [runInit, tasksEvidenced, securityChecked],
  [integrationGreen, runResult, prOpen]⟩
-- merge is never grantable.
def sMerge : Step := ⟨merge, true, [prOpen, humanEnd], [merged]⟩

-- release-conductor (preconditions 1-4), incident-watch, ops-intake.
def sPrep : Step := ⟨prep, true, [merged, recipeCommitted, cleanDefault, verifySkillLive,
  humanEnd], [releasePrepped]⟩
def sReleaseMerge : Step := ⟨releaseMerge, true, [releasePrepped, humanEnd], [releasePrMerged]⟩
def sStage : Step := ⟨stage, false, [releasePrMerged, freshSubagents], [staged]⟩
def sDeploy : Step := ⟨deploy, true, [staged, humanEnd], [deployed]⟩
def sVerifyProd : Step := ⟨verifyProd, false, [deployed], [verifiedInProd]⟩
def sProbe : Step := ⟨probe, false, [deployed], [probed]⟩
def sIntakeSync : Step := ⟨intakeSync, false, [verifiedInProd], [itemResolved]⟩

/-! ## Semantics -/

def run (avail : List Fact) : List Step → Option (List Fact)
  | []      => some avail
  | s :: ss => if s.pre.all (fun f => avail.contains f) then run (avail ++ s.post) ss else none

def reaches (env goal : List Fact) (tmpl : List Step) : Bool :=
  match run env tmpl with
  | some fs => goal.all (fun f => fs.contains f)
  | none    => false

/-- Unattended shape: after the grant step, the only human step is a merge or a release
    step that the release templates mark human. -/
def noHumanAfterGrant : Bool → List Step → Bool
  | _, []       => true
  | seen, s :: ss =>
    (!(seen && s.human) || s.id == merge) && noHumanAfterGrant (seen || s.id == grant) ss

def envFull : List Fact :=
  [gitignored, skillsCurrent, freshSubagents, humanStart, humanEnd, recipeCommitted, cleanDefault]

/-- A repo with no test loop and no tests: the bare case. -/
def envBare : List Fact := envFull

/-- A repo that already has the loop and a net over the touched modules. -/
def envReady : List Fact := envFull ++ [verifyLoop, regressionNet]

def deliveryGoal : List Fact :=
  [merged, tasksEvidenced, newFeaturesProven, integrationGreen, specLinted, planGated,
   regressionNet, securityChecked]

/-! ## Templates -/

/-- The template after this check: verify-skill (mapped and live, not proven) and branch. -/
def featureUnattended : List Step :=
  [sSpec, sLint, sPlan, sInstaller, sSafetyNet, sVerifySkill, sGatePlan, sGrant, sBranch,
   sConductor, sSecurity, sFinish, sMerge]

/-- The template before the owner's test-safety-net review (iteration I6 of the spec). -/
def templateI6 : List Step :=
  [sSpec, sLint, sPlan, sVerifySkill, sGatePlan, sGrant, sBranch, sConductor, sFinish, sMerge]

/-- The spec's template at iteration I3/I4: no verify-skill step, no branch step. -/
def templateI4 : List Step :=
  [sSpec, sLint, sPlan, sGatePlan, sGrant, sConductor, sFinish, sMerge]

/-- The spec's template at iteration I5: verify-skill demanded proven features; no branch. -/
def templateI5 : List Step :=
  [sSpec, sLint, sPlan, sVerifySkillOld, sGatePlan, sGrant, sConductor, sFinish, sMerge]

def releaseTemplate : List Step :=
  [sPrep, sReleaseMerge, sStage, sDeploy, sVerifyProd, sProbe, sIntakeSync]

/-! ## Theorems -/

/-- The new template is satisfiable and reaches the delivery goal. -/
theorem feature_valid : reaches envFull deliveryGoal featureUnattended = true := by decide

/-- After the grant, no human step until the merge: the run can be left alone. -/
theorem feature_unattended_shape : noHumanAfterGrant false featureUnattended = true := by decide

/-- In a bare repo every step is needed: removing any one of the 13 breaks the plan or goal. -/
theorem feature_every_step_needed :
    ∀ i : Fin 13, reaches envBare deliveryGoal (featureUnattended.eraseIdx i) = false := by
  decide

/-- Gap found by the owner: without verifier-installer and test-safety-net, a bare repo
    never gets a regression net, so the I6 template cannot reach the goal. -/
theorem templateI6_invalid : reaches envBare deliveryGoal templateI6 = false := by decide

/-- The two steps are conditional, not ceremony: in a ready repo the template without them
    still reaches the goal, so their checks pass at once there and `next` moves on. -/
theorem ready_repo_skips_net :
    reaches envReady deliveryGoal
      ([sSpec, sLint, sPlan, sVerifySkill, sGatePlan, sGrant, sBranch, sConductor, sSecurity,
        sFinish, sMerge]) = true := by decide

/-- Order matters: the net must exist before the conductor runs, because the conductor's
    verify and integration runs are what turn a broken old behaviour into a red check. -/
theorem net_before_conductor_required :
    reaches envBare deliveryGoal
      [sSpec, sLint, sPlan, sVerifySkill, sGatePlan, sGrant, sBranch, sConductor, sInstaller,
       sSafetyNet, sSecurity, sFinish, sMerge] = false := by decide

/-- Gap found: the I4 template cannot reach the conductor (no branch, no verify skill). -/
theorem templateI4_invalid : reaches envFull deliveryGoal templateI4 = false := by decide

/-- Gap found: the I5 rule (plan features already proven) can never hold before the build. -/
theorem templateI5_invalid : reaches envFull deliveryGoal templateI5 = false := by decide

/-- Even with a branch step added, the I5 verify rule stays unsatisfiable. -/
theorem i5_rule_unsatisfiable :
    reaches envFull deliveryGoal
      [sSpec, sLint, sPlan, sInstaller, sSafetyNet, sVerifySkillOld, sGatePlan, sGrant, sBranch,
       sConductor, sSecurity, sFinish, sMerge] = false := by decide

/-- Without fresh subagents (no independent reviewer/verifier), no template reaches the goal:
    the only correct answer is STOP. -/
theorem no_fresh_agents_stop :
    reaches (envFull.erase freshSubagents) deliveryGoal featureUnattended = false := by decide

/-- A stale installed skill blocks the unattended lint, so the run must reinstall first. -/
theorem stale_skills_stop :
    reaches (envFull.erase skillsCurrent) deliveryGoal featureUnattended = false := by decide

/-- If .skill-contract is not ignored, the grant (and so the run) cannot happen. -/
theorem not_ignored_stop :
    reaches (envFull.erase gitignored) deliveryGoal featureUnattended = false := by decide

/-- Backward from the user's outcome: delivery to production composes after the merge. -/
theorem end_to_end_valid :
    reaches envFull [verifiedInProd, itemResolved, probed, tasksEvidenced]
      (featureUnattended ++ releaseTemplate) = true := by decide

/-- Every release step is needed for the production outcome. -/
theorem release_every_step_needed :
    ∀ i : Fin 7, reaches envFull [verifiedInProd, itemResolved, probed]
      (featureUnattended ++ releaseTemplate.eraseIdx i) = false := by decide

/-- The release stage cannot be left alone end to end: prep, the release PR merge and the
    deploy need the human, so a fully unattended delivery to production is impossible. -/
theorem release_needs_human :
    noHumanAfterGrant false (featureUnattended ++ releaseTemplate) = false := by decide
