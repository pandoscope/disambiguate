# Grilling promotion session — reference

Consulted from SKILL.md at session end, for the step that asks the candidates.
The steps around it are [recording.md](recording.md#session-end).

The extraction sub-agent hands back candidates.
Put them to the principal as ordinary grilling questions,
in a session of their own with its own number:
its own session JSON, the same renderer and the same page,
and no card type of its own.
Everything in SKILL.md and [format.md](format.md) holds for it.

## Where it records

The promotion session records on the same pull request as the session it follows:
on that session's branch, with that session's records.
That pull request is its own, and no backlog.
Its mode report is the plain `resolve-store.sh mode` of SKILL.md step 1.
The store clone is still on the branch that `record.py open` made for this session,
so the report leaves out that branch's records and names any other session's records that are unmerged.
A branch an earlier session opened is backlog, though the clone is still on it.
With only its own records unmerged, nothing blocks, and no backlog ruling is needed.

## What the session shows

- each proposal that the extraction pass wrote;
- each pending proposal that the session's records support or contradict;
- each drift on an active rule.

It counts the untouched pending proposals in one line,
in the context of its first question.

## A candidate as a question

Each candidate is one question.
Its context holds:

- the candidate's original wording;
- a shortened recommendation;
- the evidence, with the count of sessions behind it;
- each neighbouring rule of the active set, with its id and counters.

The verdicts on a candidate are these seven:

- **promote as recommended**;
- **promote reworded**;
- **split**;
- **fold**;
- **replace an active rule**;
- **leave as proposal**;
- **decline**.

## Two layers

The question has two layers.
Its first two options are the two verdicts that you find most plausible for that candidate.
Its third option is **another verdict**.

**another verdict** opens one follow-up question about the same candidate.
Its options are the verdicts that the first layer did not list, at most three at a time, most plausible first.
A verdict left over after that goes through the free-text slot the renderer appends.
The principal's own wording goes through the free-text slot, in either layer.

The follow-up is an ordinary question with the next number of the session.
The follow-up's context names the candidate's first question by its id,
for example "Follows S2Q3, another verdict."
On recording, the follow-up's record carries `drill_down_of`,
which names the record of the candidate's first question
(`drill_down_of_slug` while both are drafts of one batch).

The cap of three listed options per question stays.
No question type is added to the session contract.

## Rulings on a candidate

- A promoted rule needs an id.
  An option that promotes proposes the rule's id in the option's text,
  and the principal confirms it by choosing that option.
- A candidate that already has a verdict from the principal is not asked again.
  Name the earlier verdict and carry its wording over.
- A wording the principal gives in free text is confirmed word for word in chat before the commit is written.
- **leave as proposal** promotes nothing and holds back nothing:
  the session's pull request is still approved with its records.

The session writes one `pref-promote:` commit per promoted rule on the session's pull request,
in the form the store's conventions give it.
A verdict that promotes more than one rule, such as a **split**, gets one commit for each rule.
