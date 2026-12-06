# Skipped remarks come back to the judge

A live trial on a real project (#26) lost a rule the person had given about 8 times in their history: "don't implement Android, iOS only: I'll make parity tickets later". Each time it reads like a one-off for the task at hand, so Claude ran `nsit skip`, even though the judge had said LESSON. A skip kept only Claude's reason, never the person's words, so the next session couldn't tell the remark had been said before. So it could be said a ninth time, which is the very thing the plugin exists to prevent.

The decision:

- **A skip keeps the person's words.** Each skipped message is kept as a **skipped remark**: redacted like every other write (ADR 0005), in a gitignored file inside `.claude/nsit/`, never committed. A skipped remark is something Claude judged not worth keeping, and it may be private ("make it gold for my screenshot"). The last 20 are kept, newest first, at any age.
- **The judge sees them.** The background judge (ADR 0004) gets the skipped remarks with each typed message and may answer `RETURNING <n>`, alongside `LESSON` and `NONE`. That makes the message a **returning remark**.
- **The second telling is enough.** At `Stop`, a returning remark sends Claude back once, even if it already skipped this turn. Claude is shown the earlier words and date (and whether the judge called that one a lesson too), and asked to record it as a lesson. It may still skip once it knows; that second skip is final.
- **One place for one remark.** When the lesson is recorded, the skipped remark it returned from is dropped. Saying it again after that is a repeated correction of the lesson.
- **A first skip stays final**, even when the judge said LESSON. Saying something once is allowed.

## Considered Options

- **Word overlap** (the way repeated corrections are matched against lessons): rejected. The person's real history has the same remark with typos and in other words ("dont implement adntoid just do pairity tickets"), which word overlap misses. The judge already runs on every message, so this adds no model call.
- **Refusing the second skip outright**: rejected. Claude would be trapped whenever the judge is wrong; being told "the person said this again" should be enough.
- **Challenging every skip the judge disagrees with**: rejected. It changes every turn, not only repeats, and would make Claude argue over real one-offs.
- **Keeping 50 skipped remarks**: rejected for 20. A remark said again only now and then barely costs the person anything; one said often will still be in the last 20. It also keeps the judge's prompt small.
- **Keeping skipped remarks in the committed `log.jsonl`**: rejected. It would share remarks Claude judged private or throwaway with everyone on the repo.

## Consequences

The judge's prompt now carries up to 20 redacted skipped remarks, a few times today's tokens per call (still a fraction of a cent, still in the background). The README's account of what is sent to the model has to say so.
