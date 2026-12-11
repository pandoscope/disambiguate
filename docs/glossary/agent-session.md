## Agent session

<!-- d10e: auto-prune -->
<!-- Copier-vendored from the agentic-engineering-template — do NOT edit
     here; change it in the template and pull via `copier update`. The
     auto-prune marker above lets `disambiguate prune` remove this term
     from a repo that never links it. -->

One [LLM agent](llm-agent.md) conversation with a defined working set (attached repos) and
lifetime. Sessions are disposable — repos are the memory; anything durable a
session produces must land in a repo, an issue, or a
[decision record](decision-record.md) before it ends.
