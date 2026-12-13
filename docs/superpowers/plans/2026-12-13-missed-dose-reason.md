# Missed-dose reason, morning-only wellbeing, pause by question

**Spec:** `docs/superpowers/specs/2026-12-13-missed-dose-reason-design.md`
**Execution:** inline, test-first, no commits (unrelated uncommitted work is in the tree).

**Constraints:** every spoken line is a fixed template (hi, ta, mr, en); one follow-up per missed medicine; browser and engine only.

**Review focus:** health remark instead of a reason; "yaad nahi raha" after the follow-up; refusal that carries a cause;
second missed medicine gets its own follow-up; a resent sentence (amend) must not use up the follow-up.

## Task 1: reason follow-up
- `schemas.Reason` gains `refused`, `vague` (AI output). `not_given` is saved by the engine only.
- `call_engine`: `_reason_answer(text, r, confidence)`; `state.cur.followup` marks the one follow-up.
- Templates `ask_reason_vague`, `ask_reason_again`, `refused_ok`; warm-up; `nlu.EXPECT_HELP["reason"]`; dashboard labels.
- Tests: `backend/tests/test_reason_flow.py`.

## Task 2: sleep and appetite on morning calls only
- `_build_queue`: ask unless the call is the evening one and the patient has a morning medicine. Tests in the same file.

## Task 3: pause by question
- `TurnOut.pause_ms`: greeting, dose 1000; since, sleep, appetite 1500; reason, follow-ups, anything_else, greeting_inbound 2200.
- `VoiceIO.listen(endMs)` and the call page use it.

## Added during the build
- `reason_same` step for a second missed medicine; greeting ends "Abhi baat karein?" (all languages).

## Task 4: check against the real AI
- `backend/scripts/check_reasons.py`: example answers in four languages, expected reading for each.
