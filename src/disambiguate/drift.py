"""
Drift-check engine: detect prose drifting from the glossary.

Drift-checks walk the same reachable corpus as the reachability lint and
report, per rule-code, places where prose usage diverges from the
glossary's canonical form. They are fatal by default and surfaced through
the CLI's `--drift` mode, kept separate from the deterministic `--lint`
checks.
"""

from __future__ import annotations

from pathlib import Path

from .finding import DriftFinding
from .glossary import Glossary, Term
from .link_labels import LinkLabel, find_link_labels
from .lint import walk_reachable
from .mentions import Mention, find_mentions
from .parser import (
    COMMON_NOUN,
    PROPER_NOUN,
    extract_all_link_slugs,
    extract_avoided_terms,
)
from .suppressions import DriftConfig, apply_suppressions

__all__ = ["DriftFinding", "run_drift_checks"]


def _term_variants(term: Term) -> list[str]:
    """Return the spellings that count as a mention of `term`."""
    variants = [term.slug]
    if term.canonical_name is not None:
        variants.append(term.canonical_name)
    return variants


def _check_unlinked_terms(
    glossary: Glossary, corpus: dict[Path, str]
) -> list[DriftFinding]:
    """
    Report each (document, term) pair mentioned in prose but never linked.

    A single link to the term anywhere in the document satisfies the rule
    for every mention in that document. A term is never checked against its
    own defining file — a definition necessarily names itself.

    DECISION:SCOPE — self-file exemption is not in the ticket; without it
    every term file flags itself for naming its own term.
    """
    findings: list[DriftFinding] = []
    for path in sorted(corpus):
        text = corpus[path]
        linked_slugs = set(extract_all_link_slugs(text))
        for slug in sorted(glossary.terms):
            term = glossary.terms[slug]
            if path == term.path.resolve():
                continue
            if slug in linked_slugs:
                continue
            mentions = find_mentions(text, _term_variants(term))
            if not mentions:
                continue
            first = mentions[0]
            findings.append(
                DriftFinding(
                    rule_code="unlinked-term",
                    path=path,
                    line=first.line,
                    term=slug,
                    message=(
                        f"{first.matched!r} is mentioned but never linked in "
                        f"this document; link the term once, e.g. "
                        f"[{first.matched}]({slug}.md), or suppress with "
                        f"<!-- d10e: ignore[unlinked-term] {slug} -->"
                    ),
                )
            )
    return findings


def _name_spans(glossary: Glossary, text: str) -> list[tuple[int, int]]:
    """
    Return the (start, end) span of each mention of a term's canonical name.

    glossary: loaded glossary; every term's name counts.
    text: full markdown source of a document.

    Each name is matched on its own,
    so that two names which overlap in the prose both yield their span.

    DECISION:SCOPE — a name is the H2 canonical name, as the ticket says.
    A slug that differs from the name hides nothing:
    the slug `harness` of "LLM harness" must not hide the lone word.

    Returns
    -------
    Spans grouped by term; empty list when no name is mentioned.

    """
    return [
        (mention.offset, mention.offset + len(mention.matched))
        for term in glossary.terms.values()
        if term.canonical_name is not None
        for mention in find_mentions(text, [term.canonical_name])
    ]


def _lies_inside(mention: Mention, spans: list[tuple[int, int]]) -> bool:
    """
    Return True when the whole of `mention` lies inside one of `spans`.

    DECISION:SCOPE — containment, not the overlap test that masks code and links:
    an avoided phrase that reaches past a name, such as `term id` past "Term",
    is still the avoided phrase.
    An avoided word equal to a term's name lies inside every mention of it,
    so the name is never reported.
    """
    end = mention.offset + len(mention.matched)
    return any(
        span_start <= mention.offset and end <= span_end
        for span_start, span_end in spans
    )


def _terms_by_name(glossary: Glossary) -> dict[str, Term]:
    """
    Return each term keyed by its case-folded canonical name.

    DECISION:SCOPE — a name is the H2 canonical name, as in `_name_spans`.
    A label that is another term's slug and not its name passes,
    since the ticket rejects a label for another term's name only.
    """
    return {
        term.canonical_name.casefold(): term
        for term in glossary.terms.values()
        if term.canonical_name is not None
    }


def _avoided_labels(
    labels: list[LinkLabel], term: Term, avoided: list[str], names: set[str]
) -> list[Mention]:
    """
    Return the labels of links to `term` that are one of its avoided-terms.

    labels: the link labels of a document.
    avoided: the avoided-terms of `term`.
    names: the case-folded canonical name of every term.
        A label among them is the name, never the avoided-term,
        as in `_lies_inside`; `link-label` reports it where it is wrong.

    Returns
    -------
    One Mention per such label in document order; empty list for none.

    """
    forbidden = {alias.casefold() for alias in avoided} - names
    return [
        Mention(offset=label.offset, line=label.line, matched=label.text)
        for label in labels
        if label.target == term.slug and label.text.casefold() in forbidden
    ]


def _check_wrong_aliases(
    glossary: Glossary, corpus: dict[Path, str]
) -> list[DriftFinding]:
    """
    Report avoided-term uses where the canonical term is meant.

    One finding per (document, term) at the first avoided-term mention,
    in prose or as the whole label of a link to the term,
    naming the matched alias and the canonical term to use instead. A match
    inside a mention of any term's canonical name is not an avoided-term
    mention. A term is never checked against its own defining file — the
    `_Avoid_:` line itself names the aliases it forbids.
    """
    findings: list[DriftFinding] = []
    names = set(_terms_by_name(glossary))
    for path in sorted(corpus):
        text = corpus[path]
        name_spans = _name_spans(glossary, text)
        labels = find_link_labels(text)
        for slug in sorted(glossary.terms):
            term = glossary.terms[slug]
            if path == term.path.resolve():
                continue
            avoided = extract_avoided_terms(term.body)
            if not avoided:
                continue
            mentions = [
                mention
                for mention in find_mentions(text, avoided)
                if not _lies_inside(mention, name_spans)
            ]
            mentions.extend(_avoided_labels(labels, term, avoided, names))
            if not mentions:
                continue
            first = min(mentions, key=lambda mention: mention.offset)
            canonical = term.canonical_name or slug
            findings.append(
                DriftFinding(
                    rule_code="wrong-alias",
                    path=path,
                    line=first.line,
                    term=slug,
                    message=(
                        f"{first.matched!r} is an avoided-term for "
                        f"'{canonical}'; use [{canonical}]({slug}.md) "
                        f"instead, or suppress with "
                        f"<!-- d10e: ignore[wrong-alias] {slug} -->"
                    ),
                )
            )
    return findings


def _is_proper_noun(name: str) -> bool:
    """
    Derive proper-noun-ness from a term's H2 canonical name.

    A name is proper when any word carries a capital beyond the heading
    convention: an internal capital ("GitHub") or a capitalized non-first
    word ("Term Case"). A single leading capital on the first word is
    heading style, not evidence ("Widget" stays a common noun).

    DECISION:SCOPE — the ticket's "Title-Cased H2 implies proper noun" is
    undecidable for single-word H2s (every H2 here capitalizes its first
    letter), so single-leading-capital derives as common noun. Known
    misclassification: "Disambiguate". Escape hatches: a `proper-noun`
    declaration on the term, suppression, baseline.
    """
    words = name.split()
    for index, word in enumerate(words):
        if any(ch.isupper() for ch in word[1:]):
            return True
        if index > 0 and word[:1].isupper():
            return True
    return False


def _is_proper_noun_term(term: Term) -> bool:
    """
    Return whether `term` takes proper-noun casing in mid-sentence prose.

    A casing the term declares wins; otherwise the casing derives from
    the H2 canonical name (the slug when the H2 is missing).
    """
    if term.declared_case == PROPER_NOUN:
        return True
    if term.declared_case == COMMON_NOUN:
        return False
    return _is_proper_noun(term.canonical_name or term.slug)


def _expected_prose_forms(term: Term) -> set[str]:
    """
    Return the spellings of `term` accepted in mid-sentence prose.

    Common nouns expect the H2 name lowercased;
    proper nouns expect the H2 name verbatim. The hyphenated slug is also
    accepted when it is not merely a case-variant of the name (an
    identifier-shaped reference like `github-format` reads deliberately;
    a bare lowercase `github` for proper-noun "GitHub" does not).
    """
    name = term.canonical_name or term.slug
    forms: set[str] = set()
    if _is_proper_noun_term(term):
        forms.add(name)
        if term.slug.lower() != name.lower():
            forms.add(term.slug)
    else:
        forms.add(name.lower())
        forms.add(term.slug)
    return forms


_SENTENCE_ENDERS = set(".!?:;")
_MARKDOWN_MARKERS = set("-*+>#|")


def _is_sentence_initial(text: str, offset: int) -> bool:
    """
    Return True when the mention at `offset` starts a sentence or a line.

    A capital there is grammar, not drift. Sentence-initial means: start
    of text, after sentence-ending punctuation, or first word after a
    markdown structural marker (list bullet, blockquote, heading, table
    pipe) or an empty line.
    """
    index = offset - 1
    while index >= 0 and text[index] in " \t":
        index -= 1
    if index < 0 or text[index] == "\n":
        return True
    previous = text[index]
    return previous in _SENTENCE_ENDERS or previous in _MARKDOWN_MARKERS


def _check_term_case(glossary: Glossary, corpus: dict[Path, str]) -> list[DriftFinding]:
    """
    Report mid-sentence term-mentions whose casing disagrees with the term.

    The expected casing is the one the term declares, else the one its H2
    derives. One finding per (document, term) at the first offending mention.
    Sentence-initial mentions are skipped entirely. A term is never
    checked against its own defining file.
    """
    findings: list[DriftFinding] = []
    for path in sorted(corpus):
        text = corpus[path]
        for slug in sorted(glossary.terms):
            term = glossary.terms[slug]
            if path == term.path.resolve():
                continue
            expected = _expected_prose_forms(term)
            offending = [
                mention
                for mention in find_mentions(text, _term_variants(term))
                if mention.matched not in expected
                and not _is_sentence_initial(text, mention.offset)
            ]
            if not offending:
                continue
            first = offending[0]
            options = " or ".join(sorted(f"'{form}'" for form in expected))
            if term.declared_case is None:
                source = "derived from the term's heading"
            else:
                source = "the term declares"
            findings.append(
                DriftFinding(
                    rule_code="term-case",
                    path=path,
                    line=first.line,
                    term=slug,
                    message=(
                        f"{first.matched!r} disagrees with the casing "
                        f"{source}; write {options} "
                        f"mid-sentence, or suppress with "
                        f"<!-- d10e: ignore[term-case] {slug} -->"
                    ),
                )
            )
    return findings


def _check_link_labels(
    glossary: Glossary, corpus: dict[Path, str]
) -> list[DriftFinding]:
    """
    Report links whose label is the name of a term other than the target.

    One finding per (document, target, named term) at the first such link.
    The finding is about the target. A label that is no term's name, such as
    a phrase that contains one, is allowed.
    """
    findings: list[DriftFinding] = []
    terms_by_name = _terms_by_name(glossary)
    for path in sorted(corpus):
        reported: set[tuple[str, str]] = set()
        for label in find_link_labels(corpus[path]):
            target = glossary.terms.get(label.target)
            named = terms_by_name.get(label.text.casefold())
            if target is None or named is None:
                continue
            target_name = target.canonical_name or target.slug
            if label.text.casefold() == target_name.casefold():
                continue
            if (target.slug, named.slug) in reported:
                continue
            reported.add((target.slug, named.slug))
            findings.append(
                DriftFinding(
                    rule_code="link-label",
                    path=path,
                    line=label.line,
                    term=target.slug,
                    message=(
                        f"{label.text!r} names {named.canonical_name}, but "
                        f"links {target_name}; link {named.slug}.md or change "
                        f"the label, or suppress with "
                        f"<!-- d10e: ignore[link-label] {target.slug} -->"
                    ),
                )
            )
    return findings


def _read_corpus(glossary: Glossary, roots: list[Path]) -> dict[Path, str]:
    """Read every document reachable from `roots` into memory, keyed by path."""
    corpus: dict[Path, str] = {}
    for path in walk_reachable(roots, glossary):
        corpus[path] = path.read_text(encoding="utf-8")
    return corpus


def run_drift_checks(
    glossary: Glossary,
    roots: list[Path],
    config: DriftConfig | None = None,
) -> list[DriftFinding]:
    """
    Run every drift-check over the corpus reachable from `roots`.

    glossary: loaded glossary.
    roots: documents from which the corpus walk starts.
    config: config-level suppression settings, or None for none.

    Returns
    -------
    A list of DriftFinding objects; empty list means no drift. Order is
    deterministic: by document path, then rule-code order per document.

    """
    corpus = _read_corpus(glossary, roots)
    raw_findings = _check_unlinked_terms(glossary, corpus)
    raw_findings.extend(_check_wrong_aliases(glossary, corpus))
    raw_findings.extend(_check_term_case(glossary, corpus))
    raw_findings.extend(_check_link_labels(glossary, corpus))
    return apply_suppressions(raw_findings, corpus, config)
