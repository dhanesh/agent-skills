# Requirements review: Referral rewards

## Summary

The PRD states a clear problem and a goal, but the goal has no target number. Seven requirements, most without a way to test them. The biggest gaps: no rule for when a reward is earned, no failure or abuse cases, and no privacy or support needs. Three findings are high severity. After these fixes the requirements are complete.

## What this review cannot tell you

This review checks the text. It cannot tell whether these requirements match what customers, finance or support need. Only those people can confirm that. The questions below are for them.

## Findings

### 1. The goal has no target
- Where: "Increase referrals so that more new customers come from existing customers."
- Kind: missing-fit-criterion
- Severity: high
- Why: without a number and a date, nobody can say whether the launch worked.
- Ask: What share of new customers should come from referrals, and by when?

### 2. When is a reward earned?
- Where: "When a friend signs up with the link, both people get a reward."
- Kind: ambiguity
- Severity: high
- Why: "signs up" can mean creates an account, or pays for the first month. The cost differs a lot.
- Ask: Does the friend have to pay before either person gets the reward?

### 3. The reward is not decided
- Where: "The reward should be a $10 credit, or a free month, TBD with finance."
- Kind: tbd
- Severity: medium
- Why: engineering cannot build two reward types at the same cost as one.
- Ask: Which reward, and who in finance decides?

### 4. "Fast" and "easy" have no measure
- Where: "The referral page must load fast and be easy to use."
- Kind: vague-term
- Severity: low
- Why: testers cannot check "fast" or "easy".
- Ask: What load time is acceptable, and on which devices?

### 5. Abuse is not defined
- Where: "The system should prevent abuse."
- Kind: missing-failure-case
- Severity: high
- Why: self-referral with a second email is the common case. Each rule has a cost to real customers.
- Ask: Which kinds of abuse matter most, and what should happen when we suspect one?

### 6. No privacy needs
- Where: (missing)
- Kind: missing-nfr
- Severity: medium
- Why: the feature stores who referred whom, which is personal data.
- Ask: Can a customer see the names of the friends they referred? How long do we keep the link between them?

## Questions for stakeholders

- Finance: which reward, and what is the budget per month?
- Support: what do agents tell a customer whose reward did not arrive?
- Legal: do the referral terms need to be shown before sharing?
- Product: what referral share counts as success, and by when?

## Scenarios to play back

1. Ana shares her link. Ben opens it, creates an account, but never pays. Does either of them get a reward?
2. Ana refers herself with a second email address. What happens?
3. Marketing changes the reward from $10 to $15 while Ben's sign-up is in progress. Which amount does Ana get?

## Checks run

- `req_review.py scan`: 8 smells, 1 TBD, 5 of 7 NFR categories not mentioned (privacy, usability-accessibility, reliability, compatibility, operations). Failure cases not mentioned.
- Checklist sweeps: goals, stakeholders, failure cases, NFR categories, scope.
