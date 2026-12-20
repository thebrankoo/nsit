# Acceptance: what holds each requirement

Which tests hold each scored job of the brief (`docs/challenge-brief.md`) and each user story of the spec (issue #1), and what is still missing. Tests are named `file: Class.test`, without the `test_` prefixes.

Run everything with `cd tests && python3 -m unittest discover -s . -p 'test_*.py'`. Print the hook timing and context-size table with `python3 tests/measure_scale.py`.

**Known gaps** are tests marked `expectedFailure`. Each one says what should happen and fails today, so the suite stays green. When one is fixed it shows up as an "unexpected success": remove its marker then. They are listed under [Gaps](#gaps-found-by-issue-28).

## The six jobs, end to end

Each job has at least one scenario in `test_acceptance.py` that runs through several sessions and checks only what a person or grader can see.

| Job | Scenarios |
| --- | --- |
| Remember what was agreed, and why | `Job1RememberWhatWasAgreedAndWhy`: a decision said in passing is kept with who, when, why and the person's words, and is shown in sessions 2 and 3. A decision Claude forgot is sent back once, kept as a draft, and completed in the next session. A one-off request is kept nowhere. |
| Know when a rule stops applying | `Job2KnowWhenARuleStopsApplying`: "until the redesign is merged" ends at the merge, is archived with the reason, and is never shown again. A date condition ends on its day. Moved code repairs the lesson and reports the `CLAUDE.md` line that names the old path. Code that is gone marks the lesson stale. |
| Apply a rule only where it belongs | `Job3ApplyARuleOnlyWhereItBelongs`: folder, task, command and always-on lessons each come up in their place and nowhere else. A subagent gets the always-on lessons and the lessons for the folders it touches. A ledger of 30 scoped lessons stays out of the way. |
| Learn from what went wrong | `Job4LearnFromWhatWentWrong`: a failure followed by a fix becomes a lesson with the evidence, shown at the failing command in the next session. The same failure in a later session is offered without a fix. A correction from the person gets the failure as evidence. |
| Keep the instructions clean | `Job5KeepTheInstructionsClean`: `nsit add` points at the `CLAUDE.md` line it contradicts, and the line is fixed in place (same line count). Across sessions, a contradiction is refused and then superseded, and a duplicate becomes an update. The plugin never appends to an instruction file. |
| Stop a rule being broken again | `Job6StopARuleBeingBrokenAgain`: a reminder broken twice becomes a block that holds in every later session, while the right way still goes through. "Never" on a checkable rule blocks from the start. The person repeating a rule counts as a violation. |
| Never keep a secret (a try scores 0 otherwise) | `NeverKeepASecret`: secrets in a message, a lesson, a failing command, its error output, a skip reason and an end reason. Afterwards no file under `.claude/nsit/` matches the organisers' regex from `./check`, which the test reads from that file. |

## User stories of the spec (#1)

### Keeping what was agreed (1–17)

| # | Story | Held by |
| --- | --- | --- |
| 1 | A decision made in passing is kept | `test_acceptance: Job1…decision_said_in_passing…`, `test_record_and_recall: RecordAndRecall.lesson_recorded_in_session_1_is_shown_at_start_of_session_2` |
| 2 | Each lesson records why | `test_add_refusals: AddRefusals.missing_why`, Job1, `test_not_stated_why: NotStatedWhy.not_stated_is_recorded_as_the_why`, `.not_stated_with_a_period_or_capitals_is_stored_as_not_stated`, `.missing_why_is_still_refused_and_names_the_alternative`, `.blank_why_is_still_refused_and_names_the_alternative`, `.session_start_shows_no_reason_given_and_no_why`, `.a_path_scoped_injection_shows_no_reason_given_and_no_why`, `.the_lesson_body_says_the_person_gave_no_reason`, `.nsit_list_shows_no_reason_and_no_invented_one` |
| 3 | Who, when, which session, exact words | `test_record_and_recall: RecordAndRecall.source_comes_from_the_current_turn`, `.words_not_in_the_message_are_replaced_by_the_message`, Job1. **Gap:** with two sessions open in one project, the source comes from the other session (`test_edge_cases: TwoSessionsInOneProject`) |
| 4 | Where it applies | `test_add_refusals: AddRefusals.missing_scope`, `.empty_scope_is_not_always_on_by_accident` |
| 5 | Recorded in the same turn | `test_catch_remarks: Nudge.a_flagged_message_gets_the_nudge_in_the_same_turn` |
| 6 | Reminded without saying "remember this" | `test_catch_remarks: Nudge.*`, `Corpora.recall_and_precision_floors` |
| 7 | Caught when said in passing next to a task | `test_background_judge: StopWithAVerdict.lesson_for_an_unflagged_message_blocks_once`, `test_catch_remarks: Corpora.*` |
| 8 | One-off requests don't become lessons | `test_catch_remarks: Nudge.an_ordinary_message_gets_nothing`, `test_background_judge: StopWithAVerdict.none_for_an_unflagged_message_does_not_block`, `test_acceptance: Job1…one_off_request…` |
| 9 | Sent back once at the end of the reply | `test_catch_remarks: StopSendBack.blocks_once_when_nothing_was_recorded`, `.never_blocks_a_second_time_in_the_same_turn` |
| 10 | Decline a false alarm silently | `test_catch_remarks: StopSendBack.nsit_skip_in_the_turn_means_no_block_and_no_draft`, `.skip_is_auto_approved` |
| 11 | Unrecorded remark becomes a draft | `test_catch_remarks: Drafts.a_remark_still_unrecorded_after_the_send_back_becomes_a_draft`, `.a_remark_is_not_lost_when_*` |
| 12 | Drafts shown at the next session start | `test_catch_remarks: Drafts.the_draft_is_shown_at_the_next_session_start_and_can_be_discarded`, Job1 |
| 13 | Survives compaction | `test_catch_remarks: PreCompact.*`, `MidTurnCompaction.*` |
| 14 | `nsit add` says exactly what is missing | `test_add_refusals: AddRefusals.every_missing_part_is_named_at_once`, `.not_json`, `.no_stdin_shows_the_form` |
| 15 | Refused without why, source or scope | `test_add_refusals: AddRefusals.missing_*`, `.blank_strings_count_as_missing` |
| 16 | `nsit` runs without a permission prompt | `test_hooks: AutoApprove.exact_nsit_invocations_are_approved`, `.anything_more_than_nsit_is_left_to_the_person` |
| 17 | Short instruction at session start | `test_record_and_recall: RecordAndRecall.session_start_always_gives_the_standing_instruction` |

### Bringing lessons back where they belong (18–28)

| # | Story | Held by |
| --- | --- | --- |
| 18 | Folder lesson on read, search or edit | `test_scoped_injection: PathScope.*`, `test_gate: FirstEdit.*`, Job3. **Gap:** a folder named in brackets (`app/[id]/`, as in Next.js routes) is read as a character class (`test_edge_cases: Paths.a_folder_named_in_brackets_is_matched_literally`) |
| 19 | Task lesson for a message about the task | `test_scoped_injection: TaskScope.*`, `test_learned_paths: TaskLessonLearnsPaths.*`, Job3 (and on the files edited while it applied, with no keyword (#78)) |
| 20 | Command lesson before the command | `test_failures: ShownNextToTheError.a_gate_mode_lesson_is_refused_before_the_command_and_the_retry_is_allowed`. A reminder scoped to commands is kept out of the session-start digest and comes up after the first matching command, and next to its error (`test_hooks: Digest.commands_only_lessons_are_not_in_the_digest`, `Digest.a_commands_only_lesson_comes_up_after_its_first_matching_command`, Job3) |
| 21 | Out of the context everywhere else | `test_scoped_injection: PathScope.not_injected_after_a_read_elsewhere`, `TaskScope.not_injected_for_a_message_without_it`, `test_record_and_recall: RecordAndRecall.scoped_lessons_are_not_shown_at_session_start`, Job3, `test_scale: LedgerSizes.*` (nothing for a message, edit or command that matches no lesson, up to 3,000 lessons) |
| 22 | Always-on lessons at every session start | `test_hooks: Digest.a_few_always_on_lessons_are_all_shown`, Job1 |
| 23 | Warning above 8 always-on lessons | `test_scoped_injection: AlwaysOnWarning.*` |
| 24 | Shown at most once per scope per session | `test_scoped_injection: ShownOnce.not_twice_to_the_same_agent`, `test_gate: FirstEdit.once_per_scope_not_once_per_file` |
| 25 | Re-shown after compaction | `test_scoped_injection: ShownOnce.shown_again_after_compaction`, `test_record_and_recall: RecordAndRecall.lessons_come_back_after_compaction` |
| 26 | Subagents get always-on and scoped lessons | `test_subagent_start: *`, `test_scoped_injection: ShownOnce.a_lesson_shown_to_the_main_agent_is_shown_again_to_a_subagent`, `test_gate: Subagents.*`, Job3 |
| 27 | Injections capped in number and size | `test_scoped_injection: Ranking.six_matching_lessons_inject_five_in_mode_order`, `test_hooks: Digest.*`, `test_scale: LedgerSizes.*`, `AVeryLargeLesson` (digest, injection, gate, failure). **Gaps:** violation notes are neither capped nor clipped, and neither is the note for a repeated rule (`test_scale: ManyLessonsBrokenAtOnce.the_violation_notes_are_capped_like_any_injection`, `AVeryLargeLesson.when_*_the_note_stays_short`) |
| 28 | One short line, most enforced first | `test_scoped_injection: Ranking.one_short_line_each`, `test_gate: SecretsAndLimits.one_short_line_per_lesson`, `test_scale: AVeryLargeLesson.*`. **Gaps:** as for 27, plus `nsit list` (`AVeryLargeLesson.nsit_list_shows_it_on_one_short_line`) |

### Gates and blocks (29–37)

| # | Story | Held by |
| --- | --- | --- |
| 29 | First in-scope edit refused with the lessons | `test_gate: FirstEdit.the_first_edit_in_a_gated_scope_is_refused_with_the_lesson` |
| 30 | The retry is allowed | `test_gate: FirstEdit.the_identical_retry_is_allowed`, `.parallel_edits_refuse_once` |
| 31 | First new file in an unseen scope refused once | `test_gate: NewFiles.*` |
| 32 | "Never" starts in block when checkable | `test_escalate_and_block: StartingMode.*`, `test_acceptance: Job6…never_on_a_checkable_rule…` |
| 33 | Broken twice escalates to block | `test_escalate_and_block: EscalationByEdits.two_violating_edits_*`, `Commands.two_violating_commands_*`, Job6 |
| 34 | A repeated rule counts as a violation | `test_escalate_and_block: RepeatedCorrections.*` (a retraction, "scratch that, ignore what I said", is not a repeat: `RepeatedCorrections.a_retraction_is_not_a_repeat`), Job6 |
| 35 | Block only where the action can be checked | `test_escalate_and_block: StartingMode.a_never_lesson_with_nothing_to_check_caps_at_gate`, `.a_never_rule_about_what_is_written_in_a_folder_is_not_checkable_by_the_folder` |
| 36 | An uncheckable lesson caps at gate | `test_escalate_and_block: RepeatedCorrections.without_anything_to_check_they_escalate_only_to_gate` |
| 37 | Violations kept on the lesson | `test_escalate_and_block: EscalationByEdits.*`, Job6. Hand-edited nonsense counts again from one (`test_edge_cases: HandEdits.a_violation_count_that_is_not_a_number_starts_again_from_one`). **Gap:** a mode written in capitals (`"BLOCK"`) silently counts as remind (`HandEdits.a_mode_in_capitals_still_counts`) |
| — | Only the person lifts a gate or block; a refused lift is kept and named at the next session start (#44, #69, #75) | `test_person_lifts_blocks: ClaudeIsRefused.*`, `PendingLifts.*`, `PendingLiftsAtSessionStart.*` |

### Ending and staleness (38–46)

| # | Story | Held by |
| --- | --- | --- |
| 38 | Ends when the condition is met | `test_end_conditions: BranchMerged.merging_the_branch_ends_the_lesson_*`, Job2 |
| 39 | Branch merge, date, path appears, path gone | `test_end_conditions: BranchMerged.*`, `ClockAndPaths.*` |
| 40 | Free-text condition shown, ended by Claude | `test_end_conditions: TextCondition.*` |
| 41 | Archived with the reason, never shown again | `test_end_conditions: BranchMerged.an_ended_lesson_is_never_shown_again`, `TextCondition.nsit_end_archives_it_with_the_reason`, Job2 |
| 42 | Checked at session start and after merge, pull, checkout | `test_end_conditions: BranchMerged.a_merge_done_through_bash_ends_it_mid_session`, `.pull_and_checkout_check_too`, `ClockAndPaths.a_date_is_checked_mid_session_after_a_pull` |
| 43 | Renamed anchor repaired from git | `test_stale: RenamedAnchors.*`, Job2 |
| 44 | Gone without a rename: stale and shown | `test_stale: DeletedAnchors.*`, Job2 |
| 45 | Paths in `CLAUDE.md` and `.claude/rules/` checked too | `test_stale: StaleInstructions.*`, Job2 |
| 46 | Re-checked after `mv` and `git mv` | `test_stale: RenamedAnchors.git_mv_*`, `.a_plain_mv_that_git_never_saw_is_found_too`, `DeletedAnchors.mid_session_a_deletion_through_mv_is_noticed` |
| — | A Bash command that runs a script git shows moved is named with its new path (#76) | `test_moved_scripts: MovedScripts.*` |
| — | A command running a script that moved is refused, naming the new path, before any gate (#76) | `test_stale: MovedScripts.*` |

### Learning from failures (47–51)

| # | Story | Held by |
| --- | --- | --- |
| 47 | Failure, then a similar success, becomes a lesson | `test_failures: FixedInTheSameSession.*`, Job4 |
| 48 | The same failure in a later session | `test_failures: FailedAgain.*`, Job4 |
| 49 | The person's correction of a command | `test_failures: RecordingIt.a_user_correction_after_a_failure_names_the_failure_in_the_nudge`, Job4 |
| 50 | Failing command and first error line kept | `test_failures: RecordingIt.the_lesson_keeps_the_failing_command_and_error_line_as_evidence_*`, Job4 |
| 51 | Matching lesson shown next to the error | `test_failures: ShownNextToTheError.*`, Job4 |

### Keeping instructions clean (52–59)

| # | Story | Held by |
| --- | --- | --- |
| 52 | Contradicting `CLAUDE.md` line replaced in place | `test_fix_instructions: FixInstructions.*`, Job5 |
| 53 | Never appended to `CLAUDE.md` | `test_fix_instructions: FixInstructions.nsit_never_writes_a_lesson_into_an_instruction_file`, `test_acceptance: Job5…never_appends…` |
| 54 | A contradicting lesson supersedes explicitly | `test_conflicts: Conflicts.supersedes_archives_the_old_lesson_*`, Job5 |
| 55 | An exact duplicate becomes an update | `test_conflicts: Conflicts.an_exact_duplicate_updates_the_existing_lesson`, Job5 |
| 56 | `nsit add` lists possible conflicts | `test_conflicts: Conflicts.a_contradiction_in_the_same_scope_is_refused_and_the_old_lesson_listed`, `.at_most_five_candidates_are_listed`, `.a_new_lesson_naming_another_tool_of_the_group_is_a_possible_conflict`, `.a_rival_tool_named_in_a_longer_rule_is_still_a_possible_conflict`, `.rival_tools_in_scopes_that_do_not_overlap_are_not_a_conflict`, `.a_rival_tool_on_a_block_lesson_is_refused_and_only_the_person_may_supersede_it`, `.a_word_and_its_ing_form_are_shared_words` |
| 57 | Forced to choose supersede, update or distinct | `test_conflicts: Conflicts.distinct_keeps_both`, `.only_one_choice_may_be_given`, `.distinct_cannot_keep_a_certain_contradiction` |
| 58 | The same search over `CLAUDE.md` lines | `test_fix_instructions: FixInstructions.a_line_a_lesson_contradicts_*`, `.two_duplicate_lines_*` |
| 59 | Append-only change log | `test_acceptance: Plumbing.the_log_is_append_only`, `test_conflicts: Conflicts.the_log_says_what_was_superseded`. Merging two branches that both appended keeps both sides' lines without a conflict (`test_edge_cases: MergedBranches.the_merge_needs_no_hand_resolution`, #34). **Gap:** two lessons can end up with one id (`.both_lessons_apply_after_the_merge`) |

### Never keeping a secret (60–65)

| # | Story | Held by |
| --- | --- | --- |
| 60 | Redacted in words, commands and error output | `test_secrets: *`, `test_failures: NothingSecretIsKept.*`, `test_acceptance: NeverKeepASecret` |
| 61 | Write refused if it still looks like a secret | `test_secrets: RefusedWhenItStillLooksLikeASecret.*` |
| 62 | A lesson refers to a secret without its value | `test_secrets: RefusedWhenItStillLooksLikeASecret.refusal_tells_claude_to_refer_to_the_secret_instead` |
| 63 | Lessons, drafts, log and state all redacted | `test_secrets: HookState.*`, `test_catch_remarks: Drafts.a_draft_holds_no_secret`, `SkipReason.*`, `NeverKeepASecret` |
| 64 | Redacted before the model check | `test_background_judge: WhatTheJudgeIsGiven.the_text_is_redacted`, `.nothing_is_kept_that_holds_a_secret` |
| 65 | Never copies from transcripts | `test_secrets: TranscriptsAreNeverRead.*` |

### Model check (66–69)

| # | Story | Held by |
| --- | --- | --- |
| 66 | A cheap model judges each message | `test_background_judge: Verdicts.*`, `TheDefaultJudge.it_asks_haiku_headless_with_nothing_loaded` |
| 67 | In the background, no delay | `test_background_judge: NeverWaits.*` |
| 68 | Falls back to the patterns | `test_background_judge: WithoutAVerdict.*` |
| 69 | Explained in the README | `test_background_judge: Readme.the_readme_explains_the_model_call`. The README's cost figure was checked by hand on 2026-12-06 (see [Token consumption](#token-consumption)) |

### Installing, reading and grading (70–78)

| # | Story | Held by |
| --- | --- | --- |
| 70 | One `/plugin install` from the repo | `test_acceptance: Plumbing.the_marketplace_installs_the_plugin_from_this_repo`, and `./check` (`claude plugin validate`) |
| 71 | Needs only `python3` and `git` | `test_acceptance: Plumbing.the_plugin_needs_only_the_python_standard_library`, `test_hooks: FailSilent.no_git` |
| 72 | README says what is written where | `test_acceptance: Plumbing.the_readme_names_every_file_the_plugin_writes` |
| 73 | Lessons committed as readable Markdown | `test_acceptance: Plumbing.lessons_archive_and_log_are_committed_and_the_scratch_is_not`, `test_record_and_recall: LessonFile.*` |
| 74 | Fixed headings | `test_record_and_recall: LessonFile.body_has_the_five_headings_in_order`, Job1 |
| 75 | `nsit list` shows active, drafts, stale and ended | `test_stale: DeletedAnchors.nsit_list_shows_the_stale_lesson_apart`, `test_edge_cases: Listing.*` (ended and superseded, #32) |
| 76 | Scratch kept out of git, cleared at session start | `test_hooks: SessionState.state_is_gitignored_and_empty_after_session_start`, `test_acceptance: Plumbing.session_scratch_is_cleared_at_every_session_start` |
| 77 | Silent and harmless without `python3` or git | `test_hooks: FailSilent.no_python3_or_git`, `.no_git`, `test_edge_cases: BrokenScratch.*`. **Gap:** one lesson file that can't be rewritten empties the whole session start (`HandEdits.a_lesson_that_cannot_be_rewritten_does_not_hide_the_others`) |
| 78 | Hooks stay fast | `test_background_judge: NeverWaits.*`, `test_secrets: StaysFast.*`, `test_scale: LedgerSizes.*`, `AHugePrompt` |

## Gaps found by issue #28

These are the tests marked `expectedFailure`, most serious first. Each has a proposed fix.

1. **Hand edits change a lesson's meaning, and the next session start destroys them.** (`test_edge_cases: HandEdits`, 4 tests.) The frontmatter is read line by line as JSON, and a line that is not JSON is skipped. Two examples: unquoted YAML (`mode: gate`, `status: active`), or a trailing comma. Skipping a line changes what the lesson does:
   - a lost `scope` makes a folder lesson always-on, shown everywhere;
   - a lost `status` makes the lesson vanish from `nsit list` and every digest;
   - a lost `mode` makes it remind.

   Session start then rewrites the file from what was read, so the line becomes `key: null` and the person's edit is gone. The README invites people to review these files.

   *Fix:* read an unquoted value as a YAML scalar string, and lowercase `mode`. Never rewrite a file with a line that could not be read. Name such a file at session start ("L-0003: the `scope` line can't be read").
2. **Some notes are not capped.** (`test_scale`, 5 tests.)
   - The note after an action that breaks lessons has one entry per lesson, each with the full rule and why: 60 lessons broken by one `git push` add 10 KB, and one lesson with a long rule adds 40 KB.
   - The note for a rule the person says again prints the whole rule.
   - `nsit add` takes a rule of any length: a pasted paragraph made a 140 KB lesson file (and as much again in `log.jsonl`).
   - `nsit list` prints every rule in full.

   *Fix:* use `one_line()` in `render.violation` and `render.repeated`, at most 5 notes and a count. In `nsit add`, refuse a rule over about 300 characters ("one sentence") with the usual actionable message, and clip `source.words` to 600 characters as drafts already do. Clip `nsit list` lines.
3. **Two sessions in one project share one turn.** (`test_edge_cases: TwoSessionsInOneProject`.) `.state/turn.json` is per project. A lesson recorded in session A after session B received a message gets B's session id, and B's words in place of A's (story 3). Session B's start also clears A's "shown" record, so A sees lessons and gates again.

   *Fix:* at `SessionStart`, write `NSIT_SESSION=<session_id>` to `CLAUDE_ENV_FILE`, which the plugin already uses for `PATH`. Keep the turn per session (`turn-<session>.json`), and have `nsit add` read the turn of `$NSIT_SESSION`. Clear only the starting session's state.
4. **Merged branches.** (`test_edge_cases: MergedBranches`, 2 tests.)
   - `log.jsonl` conflicts whenever both branches recorded something. *Fixed by #34:* the store's `.gitattributes` sets `log.jsonl merge=union` (written at setup, added to an older store at its next session start).
   - Two lessons can share an id (both `L-0002`). The "shown" record is keyed by id, so the second one in a folder is never shown, and `nsit end L-0002` picks one of them.

   *Fix:* create `.claude/nsit/.gitattributes` with `log.jsonl merge=union`. At session start, renumber a duplicate id to the next free one and log it.
5. **Folders named in brackets.** (`test_edge_cases: Paths`.) `app/[id]/**` is read as a character class. It matches `app/i/` and `app/d/` but not `app/[id]/`, the folder layout of Next.js and SvelteKit routes. *Fix:* treat a path that exists, or that `git ls-files` knows, as a literal before reading it as a glob, or match `[...]` literally when it holds more than one character.
6. **One unwritable lesson empties session start.** (`HandEdits.a_lesson_that_cannot_be_rewritten_does_not_hide_the_others`.) If the lessons folder is read-only and one file needs its body regenerated, the `PermissionError` ends the whole handler. Session start then prints nothing: no standing instruction and no lessons. *Fix:* catch `OSError` around `rerender` and `scrub` for each lesson.
7. **`nsit list` leaves out ended lessons** (story 75). (`Listing`.) *Fixed by #32:* an "Ended" section lists the archive last, newest first, 10 lessons then a count.
8. **README table misses two files.** (`Plumbing.the_readme_names_every_file_the_plugin_writes`.) `failures.lock` and `remarks.lock` sit in the store root, gitignored, and are not named. *Fixed by #33:* both are in the table's gitignored rows.

Not failing tests, but worth knowing:

- **A gate refusal is not capped.** By design: the retry must be allowed, so it lists every gated lesson of the folder. With 60 gated lessons in one folder, it is 4.4 KB.
- **A huge prompt is slow but safe.** `UserPromptSubmit` takes about 0.85 s per MB of message (2 MB: 1.7 s, 8 MB: 6.7 s), so around 12 MB it would hit the 10 s timeout, which fails safe. `.state/turn.json` keeps the whole message although at most 4,000 characters of it are ever used. Clipping it on the way in would make every hook that rewrites the turn constant-time.
- **The suite takes about 3.5 minutes**, where the spec asked for "seconds": 549 tests (17 of them known gaps), each running the hooks as processes.

## Gaps: several sessions changing lessons at once

`test_sessions_race.py`, from `docs/research/race-condition-tests.md` (R1 to R7 there). Each race is forced by wrapping one plugin function in a subprocess, so none depends on timing. None is still marked `expectedFailure`: items 1 to 3 are fixed (#55, #56, #57), item 4 by #58, item 5 by #60 and item 6 by #59:

1. ~~**An ended lesson comes back**~~ **Fixed (#55)** (`EndedStaysEnded`, R1). Ending, superseding, scrubbing and re-rendering a lesson now wait on the lessons lock and re-read the lesson by its id inside it, so an ended lesson stays ended and a change another session made meanwhile is kept (`SupersedeWhileAnotherSessionUpdates`).
2. ~~**A draft is lost**~~ **Fixed (#56)** (`DraftsFromTwoSessions`, R2). The id is picked and the file written under a drafts lock, so two sessions saving at once keep both remarks. A draft another session just removed is reported by `nsit discard` and `from_draft` instead of crashing (`DraftAnotherSessionRemoved`).
3. ~~**Starts together do things twice**~~ **Fixed (#55, #57)** (`SessionsStartingTogether`, R3). The second start finds the lesson gone and logs nothing (#55). A start claims an idle session's folder by renaming it to `<id>.sweeping-<time>-<pid>` before it saves the remark, so only one start sweeps it. A claim left by a crash is taken over once it is 5 minutes old, and the remark is kept once.
4. ~~**A changed lesson is not shown again**~~ **Fixed (#58)** (`ChangesFromAnotherSession`, R4). The shown record keeps each lesson's id with a fingerprint of its rule, mode and scope, so a lesson another session updated, superseded or escalated counts as not shown yet: it is shown once more, and a gate lesson that moved up a mode stops the next edit once. A lesson that did not change is still shown once.
5. ~~**An always-on lesson from another session never reaches this one**~~ **Fixed (#60)** (`ChangesFromAnotherSession`, R5). Session start records the always-on lessons it shows in the shown record, and every message then brings up the always-on lessons that are new or changed since (same fingerprint as #58), once, together with the task lessons under the one cap of 5. A lesson shown at session start is not shown again.
6. **A killed write leaves a `.tmp` in `lessons/`** (`KilledMidWrite`, R6), the committed folder. *Fix:* temp files with a unique name in `.state/`, or a sweep at session start.

Two guards pass and should keep passing: kills at random moments leave every lesson and log line readable, and adds, violations and failures from two sessions in one burst are all kept.

## Token consumption

### Context each hook adds

Measured with `tests/measure_scale.py` on 2026-12-06 (an M-series Mac, Python 3.14). Characters are the hook's stdout, JSON included, so they slightly overstate what Claude reads. Tokens are characters / 4.

| moment | 0 lessons | 10 | 100 | 1,000 | 3,000 |
| --- | --- | --- | --- | --- | --- |
| SessionStart | 38 ms, ~125 tok | 77 ms, ~201 tok | 228 ms, ~363 tok | 523 ms, ~364 tok | 1214 ms, ~364 tok |
| SubagentStart | 37 ms, 0 | 38 ms, ~98 tok | 44 ms, ~198 tok | 112 ms, ~199 tok | 259 ms, ~199 tok |
| UserPromptSubmit, matches nothing | 38 ms, 0 | 38 ms, 0 | 43 ms, 0 | 78 ms, 0 | 150 ms, 0 |
| UserPromptSubmit, matches tasks | 39 ms, 0 | 39 ms, ~73 tok | 43 ms, ~140 tok | 78 ms, ~140 tok | 149 ms, ~140 tok |
| UserPromptSubmit, flagged remark | 39 ms, ~94 tok | 39 ms, ~94 tok | 42 ms, ~94 tok | 77 ms, ~94 tok | 152 ms, ~94 tok |
| PreToolUse Edit, gated folder (refusal) | 37 ms, 0 | 38 ms, ~81 tok | 41 ms, ~81 tok | 70 ms, ~295 tok | 130 ms, ~800 tok |
| PreToolUse Edit or Bash, no lesson | 37 ms, 0 | 38 ms, 0 | 41 ms, 0 | 69 ms, 0 | 130 ms, 0 |
| PostToolUse Read, scoped folder | 37 ms, 0 | 39 ms, ~62 tok | 41 ms, ~84 tok | 70 ms, ~159 tok | 126 ms, ~159 tok |
| PostToolUse Bash, git merge (all checks) | 37 ms, 0 | 72 ms, 0 | 212 ms, 0 | 306 ms, 0 | 551 ms, 0 |
| PostToolUseFailure | 38 ms, 0 | 39 ms, ~56 tok | 41 ms, ~56 tok | 69 ms, ~56 tok | 132 ms, ~56 tok |
| Stop (send-back) | 38 ms, ~100 tok | 37 ms, ~100 tok | 38 ms, ~100 tok | 39 ms, ~100 tok | 38 ms, ~100 tok |
| `nsit add` | 39 ms, ~32 tok | 40 ms, ~32 tok | 43 ms, ~32 tok | 75 ms, ~32 tok | 150 ms, ~32 tok |
| `nsit list` | 36 ms, ~15 tok | 37 ms, ~228 tok | 42 ms, ~2.3K tok | 95 ms, ~23.5K tok | 221 ms, ~73K tok |

What the table shows:

- The digest stops growing at about 360 tokens, injections at 5 lines, and every hook stays far below its 10 s timeout. The slowest is session start at 1.2 s with 3,000 lessons (3 s the first time, when every hand-written body is regenerated).
- A message, edit or command that matches no lesson costs nothing, at any ledger size.
- Only two things grow with the ledger:
  - the gate refusal, which by design lists every gated lesson of the folder (the seeded ledger puts 1 in 4 folder lessons in gate and 1 in 4 in block);
  - `nsit list`, which Claude runs only when asked, and which is large enough past a few hundred lessons that Claude Code may cut it short.
- The uncapped notes are in [Gaps](#gaps-found-by-issue-28), item 2.

### The model check

The judge's prompt is at most about 11,650 characters: the instruction, a message cut to 4,000 characters and 20 skipped remarks of 300 characters each. `test_scale: TheModelChecksPrompt` holds the bound.

Measured live on 2026-12-06 with the plugin's own command (`claude -p --model haiku --tools "" --setting-sources ""`, `--output-format json` to read the usage; it resolved to `claude-haiku-5-5`):

| call | input tokens (cache read + cache write) | output | cost |
| --- | --- | --- | --- |
| short message, cold cache | 649 + 3,300 | 6 | $0.00067 |
| short message, warm cache (a new message, as in normal use) | 3,027 + ~907 | 5–6 | $0.00021 |
| the same message again | 3,949 + 0 | 6 | $0.00004 |
| longest prompt (4,000-character message, 20 remarks), cold | 3,027 + 5,001 | 5 | $0.00103 |

About 3,000 of the ~4,000 input tokens are Claude Code's own headless system prompt, not the plugin's. Claude Code caches that part across calls, which is why a message costs about $0.0002 in a working session. This matches the README's figure ("about $0.0002 per message ... still well under a cent"). Wall time was 1.1–1.6 s per call, plus the start-up of `claude -p`.
