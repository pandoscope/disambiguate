# Reading a returned grilling session — interpretation reference

Consulted when answers are in: what the returned JSON means, for
recording it and for answering questions about it. Authoring rules live
in [format.md](format.md); field contract in
`render/decision-context.ts`.

## What each answer says

Answer state per question: `chosen` (slot id), `freeText`,
`chosenBecause`, `amendment`,
`rejectionReasons`, `correction`, `disconfirmedPreferences`, `skipped`.
Read them as typed events, not as a preference score:

- **Picks slot 1** — weak confirmation. Preference-driven picks are the
  weakest evidence in the set: a rule that only ever "confirms" choices
  its own recommendation caused has no independent evidence behind it.
  Read the provenance before treating it as support.
- **Picks slot 2 over slot 1** — the cited rule lost to fresh judgment
  on this case. Load-bearing.
- **Picks a wildcard** — a gap in the preference model. Highest learning
  value in the set.
- **Picks free text** — a branch nobody listed. The listed options were
  the whole hypothesis space and it was wrong.
- **Correction** ("N, but actually because …") — the option is accepted
  and its stated reason replaced. The highest-signal event: prediction
  right, model wrong. Never read as a plain hit.
- **Amendment** (the page's amend field, or "N, but …" that changes what the option does rather than why) —
  the option is chosen, and what it entails changes.
  On the prediction slot it is an amended hit:
  the prediction picked the right option, but not all of what it entails.
  On any other slot the miss stands, with its amendment.
- **Skipped** — no ruling. Not a miss, not a hit, and not evidence
  either way.
- **`disconfirmedPreferences`** — rules the decider says do not apply
  here. Neither win nor loss; recorded distinctly so a rule is not
  punished for being cited where it was irrelevant.

The choice alone confirms no reason.
The chosen option's if-clause becomes the ruling's reason only when the decider ticks it as `chosenBecause`;
a listed option chosen without that tick is a silent pick.
The non-chosen options' if-clauses are recorded presumed-false unless ticked as `rejectionReasons`,
and confirmed in one line only when the record would otherwise be ambiguous.

`chosenBecause` is the chosen option's if-clause, ticked by the decider as why they chose it:
the ruling's reason, stated rather than presumed.
`rejectionReasons` are the other options' if-clauses, ticked as why the other options lost.
The two never mix: the page offers the chosen option's if-clause only as `chosenBecause`,
and the renderer refuses it among the rejection reasons.

## A paste from the page

The page's "Copy new answers" carries only the answers new or changed since the last copy;
"Copy whole session" carries every answer.
Both paste as `{"session": N, "answers": {"S«s»Q«q»": {…}}}`,
where `"answer": "A2"` is `chosen: 2` and every other key is the answer state field of its name.
Merge a paste into the session JSON:
each entry replaces that question's answer,
and questions the paste does not name keep their answers.
An empty entry `{}` clears that question's answer:
the decider took back an answer they had copied, so remove it and the question is open again.
An entry for a question answered before is a revisit.

## Prediction vs recommendation

Two different claims, scored apart:

- **Prediction** = slot 1, what the preference set says the user picks.
  `preference-driven` when it cites rules, `cold` when no rule applied.
- **Recommendation** = the agent's honest best. Slot 2 when the two
  diverge; the divergence being visible is the point — it is the
  echo-chamber gauge.

Hit rates are reported in those two streams separately.
Preference-driven must beat cold or the preference memory is not
earning its context budget. A near-perfect preference-driven rate is a
smell — grilling gone soft, or an echo chamber — not success. Cold
misses score nothing against the preference model (there was none):
they are judgment calibration, and the best seeds for new rules.
Near-ties are never counted as misses.
Amended hits are a stream of their own in the hit rates:
never a plain hit, never a miss,
and no confirmation of the rules that drove the prediction: only plain hits confirm rules.

## Scores

A displayed percent is a share of that question's total, not a
confidence. Its parts: matched preference weights (normalized 2^-i by
rank) plus the agent's own `agentScore`, capped so agent judgment never
outvotes the top-ranked preference. The free-text slot carries
`noneScore` — the agent's estimate that none of the listed options fit.
A high one that the answer confirms means the options were badly drawn,
which is a finding about the question, not about the user.
