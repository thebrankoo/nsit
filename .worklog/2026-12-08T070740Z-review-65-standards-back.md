# Review of #65: standards report back

## Their words

none (no new message from the person since my last entry; the text that arrived was the standards review agent's report)

## What I did

The standards review agent reported. It says it found no hard violations. It lists judgement calls: the module docstring, ADR 0006 and the GLOSSARY "Failure" entry still say a failure keeps its "first error line"; `tests/harness.py` lists the tests that import plugin internals and does not list the new one; `only_looks` is public while the other helpers in `failures.py` are underscored; and `_lines` is a vague name. I have not checked these claims myself yet and have changed nothing. The spec review agent has not reported yet. I have not merged.

## Files changed

none (only this entry)

## Where it stands

Waiting for the spec review agent. The merge is not done.
