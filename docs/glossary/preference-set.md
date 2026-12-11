## Preference set

<!-- d10e: auto-prune -->
<!-- Copier-vendored from the agentic-engineering-template — do NOT edit
     here; change it in the template and pull via `copier update`. The
     auto-prune marker above lets `disambiguate prune` remove this term
     from a repo that never links it. -->

The active preference rules of the decision store: `preferences.json` is the
machine-owned source of truth, `preferences.txt` its render and the only file
injected into [LLM agent](llm-agent.md) sessions, kept under a hard token budget. Confirmation
counters are the one sanctioned edit; promotion of new rules is human-only.
