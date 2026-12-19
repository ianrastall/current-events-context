"""Keep external-link labels that are part of a sentence in rendered entry text.

The pinned extractor treats every external-link label as citation text, so a
sentence such as "hold a [url press conference] to announce" loses words. This
module decides from the source line alone which labels belong to the sentence.
Deterministic and offline. Links and citations are not changed.
"""
from __future__ import annotations

import re

import mwparserfromhell as mw

from seed import plaintext
from seed.extract import fragment

# A sentence that stops on one of these still needs the link label as its object.
_OBJECT_WORDS = frozenset("a an the on as at of to in with for by from about his her its their this that".split())
_TERMINATORS = tuple(".!?:\"\u201d'\u2019)]")


def _visible(source):
    """Approximate reader-visible prose, for judging where a link sits."""
    text = re.sub(r"<!--.*?-->|<ref\b[^>]*?/>|<ref\b.*?</ref\s*>", "", source, flags=re.S | re.I)
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"\{\{[^{}]*\}\}", "", text)
    text = re.sub(r"\[\[(?:[^\[\]|]*\|)?([^\[\]]*)\]\]", r"\1", text)
    return re.sub(r"<[^>]*>|''+", "", text)


def _bracketed(source):
    """(start, end, node) for each bracketed external link outside refs and templates."""
    code = mw.parse(source)
    hidden = set()
    for tag in code.filter_tags(recursive=True):
        if str(tag.tag).lower() == "ref" and tag.contents:
            hidden.update(id(n) for n in tag.contents.filter_external_links(recursive=True))
    for template in code.filter_templates(recursive=True):
        for param in template.params:
            hidden.update(id(n) for n in param.value.filter_external_links(recursive=True))
    found, cursor = [], 0
    for node in code.filter_external_links(recursive=True):
        start = source.find(str(node), cursor)
        if start < 0:
            continue
        cursor = start + len(str(node))
        if node.brackets and id(node) not in hidden:
            found.append((start, cursor, node))
    return found


def _is_prose(label, before, after):
    if not label or label[0] in "([{\"|<" or label.count("(") != label.count(")"):
        return False  # "(BBC)", a quoted headline or a malformed citation
    if before.count("(") > before.count(")") or before.rstrip().endswith(("(", "[")):
        return False
    head = before.rstrip().rstrip(",;\u2013\u2014-").rstrip()
    unfinished = bool(head) and not head.endswith(_TERMINATORS)
    if (unfinished and (not after or after.startswith(".")) and re.fullmatch(r"\S+\.[a-z]{2,}", label, re.I)
            and head.split()[-1].lower() not in _OBJECT_WORDS):
        return False  # a bare site name cited just before the full stop
    words = re.findall(r"[^\W_]+", after)
    if words:
        continues = len(words) >= 2 and after.lstrip(" '\u2019")[:1].islower()
        return continues or unfinished
    if not unfinished:
        return False
    source = re.search(r"\(([^()]+)\)$", label)
    if source and not source.group(1).isupper():
        return False  # a headline that names its publisher; "(LDS)" is an acronym
    return label[0].islower() or head.split()[-1].lower() in _OBJECT_WORDS


def restore(source):
    """(wikitext with sentence links replaced by their labels, those labels)."""
    links = _bracketed(source)
    output, kept, cursor, chained = "", [], 0, False
    for index, (start, end, node) in enumerate(links):
        gap = source[cursor:start]
        output += gap
        rest = source[end:]
        for later_start, later_end, _ in reversed(links[index + 1:]):
            rest = rest[:later_start - end] + rest[later_end - end:]
        label = _visible(str(node.title)).strip() if node.title else ""
        adjacent = chained and not _visible(gap).strip() and label[:1] not in ("", "(", "[", "{")
        chained = adjacent or _is_prose(label, _visible(output), _visible(rest).strip())
        if chained:
            output += str(node.title).strip()
            kept.append(label)
        cursor = end
    return (output + source[cursor:], kept) if kept else (source, [])


def entry_text(entry, *, wikitext=True):
    """(text, links) as plaintext.entry_text, with sentence link labels kept."""
    text, links = plaintext.entry_text(entry, wikitext=wikitext)
    raw = entry.get("raw") or ""
    if not wikitext or "[" not in raw:
        return text, links
    body, kept = restore(re.sub(r"^\s*[*:]+\s*", "", raw))
    if not kept:
        return text, links
    projected = fragment(body, source_templates=True)[0]
    restored = plaintext.entry_text({"raw": body, "text": projected, "links": []})[0]
    return restored or text, links
