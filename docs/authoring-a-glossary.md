# Authoring a glossary

This guide is for whoever writes or edits the entries of a [glossary](glossary/glossary.md).

## The reading model

Read the rendered **glossary** as a curriculum.
Its entries stand in [topological order](glossary/topological-order.md):
the prerequisites of each [term](glossary/term.md) stand above it.
An entry may only assume what the entries above it have taught.

A link from one entry to another is a [dependency](glossary/dependency.md):
the entry that holds the link builds on the entry it links.

## Terms that refer to each other

Two **terms** that refer to each other never need a cycle.
Ask whether one of them can be explained without the other.

- Neither can.
  Merge them: two **terms** that are defined through each other are one concept, and one entry holds it.
- One can.
  That one is the basic entry, and the other is the derived entry.
  The derived entry links the basic one.

A definition names only what it builds on.
The basic entry does not mention a **term** that is built on it, linked or not.
Such a mention is a cycle for the reader, even where [`disambiguate --lint`](glossary/lint.md) finds none.
No [ignore-hint](glossary/ignore-hint.md) makes such a mention right.
Delete the sentence that holds it.
Where the derived entry does not say the same, say it there.

In this example an agent is built on a model, but the entry for the model names the agent:

```markdown
## Model

A network that is trained to predict the next piece of a text.
An agent puts a **model** to work.
```

The corrected entry drops the last sentence:

```markdown
## Model

A network that is trained to predict the next piece of a text.
```

The entry for the agent says it, and links the model:

```markdown
## Agent

A [model](model.md) that runs in a loop and calls tools.
```

## Everyday English is the ground

A **glossary** is not closed.
The most basic entries link nothing and explain their **term** in plain words.
A dictionary is circular, because it explains every word by other words.
A **glossary** stops at words the reader already knows,
so the circularity of a dictionary never forces a cycle.

## Marking a mention

These rules hold in every document, a **glossary** entry included:

1. The first mention that means the **glossary term** is a link.
2. Every later mention that means it is bold.
3. An unmarked word has its everyday meaning.

An entry never links its own **term**.
In that entry, every mention that means the **term** is bold, the first one too.

The [drift-checks](glossary/drift-check.md) enforce these rules only in part:
`unlinked-term` accepts a plain later mention once the document links the **term**.

`unlinked-term` also reports a word that has its everyday meaning,
when the document never links the **term** of the same name.
Reword the sentence first.
Where the word has to stay,
an **ignore-hint** records that the everyday meaning is on purpose:

```markdown
<!-- d10e: ignore[unlinked-term] model -->
The shop sells last year's model of the bike.
```

The bracket holds the [rule-code](glossary/rule-code.md),
and the word after it is the [slug](glossary/slug.md) of the **term**.
The hint covers its own line and the line directly below.
The **slug** is optional.
Without it, the hint silences the **rule-code** for every **term** on both lines.
`unlinked-term` reports only one mention for each **term** in a document,
so the hint belongs at the mention that the finding names.

Text after the **slug** disables the hint.
When a space and more text follow the **slug**,
`disambiguate --drift` reports the finding as if the hint were absent, and does not mention the hint:

```markdown
<!-- d10e: ignore[unlinked-term] model everyday word -->
The shop sells last year's model of the bike.
```

When punctuation alone follows the **slug**, with no space, it counts as part of the **slug**.
The hint then names no **term**,
so `disambiguate --drift` reports the hint as `stale-suppression` next to the finding:

```markdown
<!-- d10e: ignore[unlinked-term] model. -->
The shop sells last year's model of the bike.
```
