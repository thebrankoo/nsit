"""Phrase patterns: which messages may state a durable decision, correction or temporary rule.

They run on every message (UserPromptSubmit) and nudge Claude to record a lesson in the same turn. Taken from
the hook prototype (branch prototype/hook-probes, FINDINGS.md, "Wording"). On wording they were not tuned on
they miss a good part of the lessons said in passing and flag a few ordinary requests, which is why Claude
gets a silent `nsit skip` and why the background model check (ADR 0004, ticket #5) backs them. The measured
recall and precision are held by tests/test_catch_remarks.py.

`flag(text)` names the patterns that matched; an empty list is no flag. `HIGH_PRECISION` is the subset that
explicitly marks something durable or temporary: no false alarm on the prototype's three corpora (one for
"until ..."). Patterns alone confirm a remark only through these.
"""
import re

V = r"(?:touch|use|using|add|adding|mock|mocking|reformat|bump|import|importing|edit|change|commit|push|call|put|create|ship|run|deploy|merge|write|hardcode|rely)"

PATTERNS = {
    # time words that make a remark durable or temporary
    "durable-time": r"\b(from now on|going forward|from here on|in (the )?future|for the time being|for now on|moving forward|for good|next time)\b",
    "until-event": r"\b(until|till|til)\b.{0,60}\b(merged?|ships?|shipped|released?|lands?|landed|fix(es|ed)?|sorted|done with|finished|over|rewrite|redesign|migration|launch(es|ed)?|cut ?over|upgrade[ds]?|is out|goes out|we get|we have|they fix|cut|is cut)\b",
    "while-we": r"\b(while we|as long as|till we|until we)\b",
    # we-statements about how the project works
    "we-habit": r"\bwe\s+(always|never|usually|normally|generally|don'?t|do not|only|use|prefer|name|call|follow|include|store|tag|prefix|format|structure|namespace|decided|agreed|moved|switched|dropped|standardi[sz]ed?|keep|pin|run|deploy|test|write|put|stick|went|go with|chose|picked|want|need to|have to|must|ban|avoid|don't do)\b",
    "we-are": r"\b(we'?re|we are|we'?ve|we have)\s+(freezing|moving|using|dropping|switching|standardi[sz]ing|migrating|deprecating|not using|stopped|moved|switched|dropped|decided|agreed|settled)\b",
    "lets-decide": r"\blet'?s\s+(go with|use|keep|stick|standardi[sz]e|switch|move to|adopt|drop|settle|always|never|not)\b",
    "decided": r"\b(decided|agreed|settled on|the decision|we chose|consensus)\b",
    # imperatives that read as standing orders
    "always-never": r"\b(always|never)\s+(?!mind\b)(use|run|commit|push|ship|touch|edit|import|call|add|write|filter|deploy|merge|mock|put|go|do|check|keep|test|set|pass|return|log|store|leave|delete|rely|start|wrap|include|mention|ask|assume|change|rename|bump)\b",
    "dont-verb": r"\b(don'?t|do not|stop|quit|no more|avoid)\s+(ever\s+)?" + V + r"\b(?!.{0,25}\b(yet|for now|right now|this time|today)\b)",
    "you-should": r"\b(you should|you must|you need to|make sure (you|to)|be sure to|please (always|prefer|use|keep|stick)|prefer\s+\w+(\s+\w+)?\s+(over|to)\b)",
    "obligation": r"\b(must|has to|have to|needs? to|should)\s+(always\s+|never\s+|not\s+)?(be|stay|run|go|use|have|live|start|end|come|happen|pass|include)\b(?<!should be)",
    "needs-env": r"\b(needs?|requires?)\s+(the\s+)?\w+(\s+\w+){0,3}\s+(running|installed|set|enabled|up|started|server|container|vpn|on)\b",
    "every-x": r"\b(every|all|each|any)\s+(new\s+)?\w+(\s+\w+){0,3}\s+(needs?|must|gets?|goes|go|should|has to|have to|are|is)\s+(\w+\s+)?(a|an|the|in|under|through|behind|to|be|split|reversible|written|tested)\b",
    # corrections
    "correction-open": r"^\W*((hmm|ok|okay|well|wait|err?)\W+)?(no|nope|nah|wrong|actually|not quite|not like that|that'?s not)\b(?!\s+(problem|worries|rush|idea|need)\b)",
    "not-how": r"\b(that'?s not how|not how we|that'?s (outdated|old|wrong|stale|dead)|is (dead|outdated|deprecated|generated|obsolete|legacy)|not anymore|anymore\b|it'?s \w+ now|the (real|actual|right|correct) (one|file|config|way|place|command))\b",
    "how-it-works": r"\b(the way it (actually|really) works|how it (actually|really) works|actually (lives?|runs?|works)|lives? in|goes? in|go in|belong in|only works (with|if|when)|breaks if|otherwise (they|it|the \w+) (hang|flake|fail|break)|or (they|it) (hang|flake|fail|break)s?)\b",
    "repeat": r"\b(i told you|told you (before|already)|said (this|it) before|(second|third|fourth|\d+th) time|how many times|as i (said|mentioned)|like i said|once again|again\W+(please|we|you|don'?t))\b",
    # reasons, conventions, notes
    "reason": r"\b(the reason (we|is|for)|for a reason|bit us|bites us|got burned|burned us|bitten|that'?s why we|because (of )?(the|our|it|we|they|that))\b",
    "convention": r"\b(convention|rule of thumb|in general|as a rule|our (style|standard|policy|rule)|house style|in this (repo|codebase|project|team|code)|for this (repo|codebase|project)|around here|here we|\w+ here (reject|want|expect|require|prefer)s?|we (do|don'?t do) it)\b",
    "heads-up": r"\b(fyi|heads up|important:|careful with|be careful|keep in mind|note that|bear in mind|just so you know|for (the )?record|remember that|remember:|don'?t forget that)\b",
    "freeze": r"\b(frozen|freeze|freezing|off.limits|hands off|leave (it|that|this|them|the \w+) alone)\b",
}
PATTERNS.update({
    "dont-any": r"\b(don'?t|dont|do not)\s+(?!(worry|understand|know|think|see|need|bother|care|have|get|change anything|forget to)\b)\w+",
    "reason-broad": r"\b(because|that'?s why|that'?s what caused|which is why|otherwise|or else|since (it|the|we|our))\b",
    "preference": r"\b(i'?d rather|i prefer|i like|i want (you|explanations|it|them|things)|i hate|i don'?t like|please keep|keep (it|them|explanations|answers|commits|prs?) (short|small|brief))\b",
    "our-x": r"\bour \w+( \w+)? (only|always|never|is|are|uses?|needs?|expects?|picks?|requires?|runs?)\b",
    "here-verb": r"\b\w+ here (follow|use|go|are|is|must|need|get)\b",
    "goes-through": r"\bgo(es)? through\b",
    "you-keep": r"\byou keep\b",
    "correction-word": r"\b(correction|scratch that|scratch the|redo it|that'?s not right)\b",
    "env-fact": r"\b(only works (on|with|if|when)|flaky (if|when|unless)|source of truth|what ci runs|(is|are|gets?) (vendored|generated|overwritten|auto-?generated)|hold off)\b",
})

# Explicit wording only. "we <verb>", "don't <verb>" and "because" are the productive patterns, and also
# the ones that catch ordinary requests.
HIGH_PRECISION = frozenset({"durable-time", "until-event", "repeat", "freeze", "correction-word",
                            "lets-decide", "decided"})

COMPILED = {k: re.compile(v, re.I) for k, v in PATTERNS.items()}


def flag(text):
    """Names of the patterns that match `text`, in a fixed order."""
    t = text.replace("\u2019", "'")
    return [k for k, rx in COMPILED.items() if rx.search(t)]


def is_confident(matched):
    """True if any of the matched pattern names is a high-precision one."""
    return any(name in HIGH_PRECISION for name in matched)


# A retraction withdraws what the person said before ("scratch that, ignore what I said ..."). It is not a repeat of
# the rule it talks about, so it never counts as a repeated correction (enforce.repeat_score). Kept apart from
# PATTERNS: it does not flag a remark, so the flags and the recall measured in tests/test_catch_remarks.py stay as they are.
RETRACTION = re.compile(
    r"\b(scratch (that|this)|strike that|take (that|it|this) back|i (take|withdraw) (that|it|this) back"
    r"|ignore (what i (said|told you)|that i said|my (last|previous) (message|remark))"
    r"|disregard (what i (said|told you)|that|my (last|previous))"
    r"|forget (what i (said|told you)|i (said|told you) (that|about))"
    r"|i (was wrong|shouldn'?t have said)|never ?mind (that|what i said))\b", re.I)


def is_retraction(text):
    """True if the message withdraws something the person said before."""
    return bool(RETRACTION.search((text or "").replace("’", "'")))
