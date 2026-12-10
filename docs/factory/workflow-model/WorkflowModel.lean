/-
  A model of the workflow.json rules (spec: docs/factory/2026-12-10-workflow-file-spec.md).

  What this proves: properties of THIS MODEL. It does not prove workflow.py. The binding
  between the two is the shared vector test (test_workflow_model_vectors.py), which runs the
  same amendment sequences through the Python tool and compares the outcomes.

  Model:
  - a step has an id and a gate flag;
  - the template is the built-in step list for the mode;
  - an amendment is skip, insert or stop; the tool accepts or refuses each one;
  - the derived list is the template with every accepted amendment applied in order;
  - `verdict` compares the file's list with the derived list, then asks `next`.
-/

structure Step where
  id   : Nat
  gate : Bool
deriving DecidableEq, Repr

inductive Amend where
  | skip   (x : Nat)
  | insert (after : Nat) (s : Step)
  | stop
deriving Repr

def Amend.isStop : Amend → Bool
  | .stop => true
  | _     => false

/-- The tool's acceptance rule. Skip: the id exists and no step with that id is a gate.
    Insert: the new step is not a gate, the anchor exists and the new id is fresh. -/
def accepts (l : List Step) : Amend → Bool
  | .skip x     => l.any (fun s => s.id == x) && l.all (fun s => s.id != x || !s.gate)
  | .insert a n => !n.gate && l.any (fun t => t.id == a) && l.all (fun t => t.id != n.id)
  | .stop       => true

def insertAfter (a : Nat) (n : Step) : List Step → List Step
  | []      => []
  | t :: ts => if t.id == a then t :: n :: ts else t :: insertAfter a n ts

def applyOne (l : List Step) : Amend → List Step
  | .skip x     => l.filter (fun s => s.id != x)
  | .insert a n => insertAfter a n l
  | .stop       => l

inductive Derived where
  | ok      (l : List Step) (stopped : Bool)
  | refused
deriving Repr

def derive : List Step → Bool → List Amend → Derived
  | l, st, []      => .ok l st
  | l, st, a :: as => if accepts l a then derive (applyOne l a) (st || a.isStop) as else .refused

/-- `next`: the first step with no evidence. -/
def next (l : List Step) (ev : Nat → Bool) : Option Step := l.find? (fun s => !ev s.id)

inductive Verdict where
  | next (s : Step)
  | done
  | stopped
  | stopRefused
  | stopTampered
deriving Repr

def verdict (tmpl : List Step) (as : List Amend) (file : List Step) (ev : Nat → Bool) : Verdict :=
  match derive tmpl false as with
  | .refused => .stopRefused
  | .ok l st =>
    if file ≠ l then .stopTampered
    else if st then .stopped
    else match next l ev with
      | none   => .done
      | some s => .next s

/-! ## Lemmas: a single accepted amendment keeps the gate sub-list -/

theorem skip_keeps_gates (l : List Step) (x : Nat)
    (h : l.all (fun s => s.id != x || !s.gate) = true) :
    (l.filter (fun s => s.id != x)).filter (·.gate) = l.filter (·.gate) := by
  induction l with
  | nil => rfl
  | cons t ts ih =>
    simp only [List.all_cons, Bool.and_eq_true] at h
    obtain ⟨ht, hts⟩ := h
    have ih' := ih hts
    by_cases hid : t.id = x
    · have hg : t.gate = false := by simp [hid] at ht; exact ht
      simp [hid, hg, ih']
    · simp [List.filter_cons, hid, ih']

theorem insert_keeps_gates (l : List Step) (a : Nat) (n : Step) (hn : n.gate = false) :
    (insertAfter a n l).filter (·.gate) = l.filter (·.gate) := by
  induction l with
  | nil => rfl
  | cons t ts ih =>
    unfold insertAfter
    split <;> simp [List.filter_cons, hn, ih]

theorem applyOne_keeps_gates (l : List Step) (a : Amend) (h : accepts l a = true) :
    (applyOne l a).filter (·.gate) = l.filter (·.gate) := by
  cases a with
  | skip x =>
    simp only [accepts, Bool.and_eq_true] at h
    exact skip_keeps_gates l x h.2
  | insert a n =>
    simp only [accepts, Bool.and_eq_true, Bool.not_eq_true'] at h
    exact insert_keeps_gates l a n h.1.1
  | stop => rfl

/-! ## Theorem 1: no accepted amendment sequence removes, adds or reorders a gate -/

theorem gates_preserved (as : List Amend) :
    ∀ (l : List Step) (st : Bool) (l' : List Step) (st' : Bool),
      derive l st as = .ok l' st' → l'.filter (·.gate) = l.filter (·.gate) := by
  induction as with
  | nil =>
    intro l st l' st' h
    simp [derive] at h
    rw [h.1]
  | cons a as ih =>
    intro l st l' st' h
    simp only [derive] at h
    split at h
    · rename_i hacc
      rw [ih _ _ _ _ h, applyOne_keeps_gates l a hacc]
    · cases h

/-! ## Theorem 2: a refused amendment anywhere gives STOP, never a step -/

theorem refused_propagates (as : List Amend) :
    ∀ (l : List Step) (st : Bool) (a : Amend),
      accepts l a = false → derive l st (a :: as) = .refused := by
  intro l st a h
  simp [derive, h]

theorem verdict_refused (tmpl file : List Step) (as : List Amend) (ev : Nat → Bool)
    (h : derive tmpl false as = .refused) :
    verdict tmpl as file ev = .stopRefused := by
  simp [verdict, h]

/-! ## Theorem 3: a file that differs from the derived list gives STOP: workflow-tampered -/

theorem verdict_tampered (tmpl file l : List Step) (as : List Amend) (st : Bool)
    (ev : Nat → Bool) (hd : derive tmpl false as = .ok l st) (hne : file ≠ l) :
    verdict tmpl as file ev = .stopTampered := by
  simp [verdict, hd, hne]

/-! ## Theorem 4: `next` never returns a step past a step that lacks evidence -/

theorem next_prefix_has_evidence (ev : Nat → Bool) :
    ∀ (l : List Step) (s : Step), next l ev = some s →
      ∃ pre post, l = pre ++ s :: post ∧ ∀ g ∈ pre, ev g.id = true := by
  intro l
  induction l with
  | nil => intro s h; simp [next] at h
  | cons t ts ih =>
    intro s h
    simp only [next, List.find?_cons] at h
    by_cases he : ev t.id = true
    · simp [he] at h
      obtain ⟨pre, post, hl, hpre⟩ := ih s (by simpa [next] using h)
      refine ⟨t :: pre, post, by simp [hl], ?_⟩
      intro g hg
      simp at hg
      rcases hg with rfl | hg
      · exact he
      · exact hpre g hg
    · simp [he] at h
      exact ⟨[], ts, by simp [h], by simp⟩

/-! ## Theorem 5 (the follow-up B failure): DONE only when every template gate has evidence -/

theorem done_means_gates_have_evidence (tmpl file : List Step) (as : List Amend)
    (ev : Nat → Bool) (h : verdict tmpl as file ev = .done) :
    ∀ g ∈ tmpl, g.gate = true → ev g.id = true := by
  intro g hg hgate
  unfold verdict at h
  split at h
  · cases h
  · rename_i l st hd
    split at h
    · cases h
    · split at h
      · cases h
      · split at h
        · rename_i hnone
          have hmem : g ∈ l := by
            have hf : g ∈ tmpl.filter (·.gate) := List.mem_filter.mpr ⟨hg, hgate⟩
            rw [← gates_preserved as tmpl false l st hd] at hf
            exact (List.mem_filter.mp hf).1
          have hall : ∀ x ∈ l, ev x.id = true := by simpa [next] using hnone
          exact hall g hmem
        · cases h

/-! ## Theorem 6: a returned step has every earlier gate proven, in the derived list -/

theorem next_after_gates (tmpl file : List Step) (as : List Amend) (ev : Nat → Bool)
    (s : Step) (h : verdict tmpl as file ev = .next s) :
    ∃ l st pre post, derive tmpl false as = .ok l st ∧ file = l ∧ l = pre ++ s :: post ∧
      ∀ g ∈ pre, ev g.id = true := by
  unfold verdict at h
  split at h
  · cases h
  · rename_i l st hd
    split at h
    · cases h
    · rename_i hfile
      split at h
      · cases h
      · split at h
        · cases h
        · rename_i s' hs
          cases h
          obtain ⟨pre, post, hl, hpre⟩ := next_prefix_has_evidence ev l s hs
          exact ⟨l, st, pre, post, hd, by simpa using hfile, hl, hpre⟩

/-! ## Theorem 7: a stricter tool keeps every gate guarantee

`workflow.py` refuses more than `accepts` does (unregistered skills, setup skills,
factory-pipeline, writes before the grant). Any acceptance rule `acc` that refuses at
least what `accepts` refuses keeps the gate sub-list, so theorems 1, 5 and 6 carry over. -/

def deriveWith (acc : List Step → Amend → Bool) : List Step → Bool → List Amend → Derived
  | l, st, []      => .ok l st
  | l, st, a :: as => if acc l a then deriveWith acc (applyOne l a) (st || a.isStop) as else .refused

theorem gates_preserved_stricter (acc : List Step → Amend → Bool)
    (hacc : ∀ l a, acc l a = true → accepts l a = true) (as : List Amend) :
    ∀ (l : List Step) (st : Bool) (l' : List Step) (st' : Bool),
      deriveWith acc l st as = .ok l' st' → l'.filter (·.gate) = l.filter (·.gate) := by
  induction as with
  | nil =>
    intro l st l' st' h
    simp [deriveWith] at h
    rw [h.1]
  | cons a as ih =>
    intro l st l' st' h
    simp only [deriveWith] at h
    split at h
    · rename_i ha
      rw [ih _ _ _ _ h, applyOne_keeps_gates l a (hacc l a ha)]
    · cases h
