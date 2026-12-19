# Sentence link labels: annual-series-1.6

Use `python -m seed.annual_linktext` for new annual editions and as the
dispatcher for all of them. Profiles 1.0-1.5 and second editions delegate to
their frozen implementations unchanged.

## Problem

The pinned extractor treats every external-link label as citation text. Where
Wikipedia used a link as part of a sentence, those words were missing from the
entry text: "hold a [url press conference] to [url announce]" became "hold a
to".

## Rule

`seed/linktext.py` decides from the source line alone. A bracketed link label
stays in the text when the sentence needs it: prose continues after the link,
or the sentence before it is unfinished and either ends on a word that needs an
object or the label starts in lower case. A label that directly follows a kept
label stays too.

It remains citation text when it is parenthesized, malformed, a quoted
headline, inside a reference or template, a source name after a finished
sentence, a trailing headline that names its publisher, or a bare site name
before the full stop.

Links, citations, roles, hierarchy and source bytes are unchanged.

## Text form

Entry text also shows template arguments as plain text (`seed/plaintext.py`),
so a 1.6 edition is published once. Do not run `annual_edition2 upgrade` on
it. The exact source line stays in the database.

## Known limit

The rule reads grammar, not meaning. A capitalized title that ends a sentence
after an ordinary word is left as a citation, as in "under the Canadian Justice
for Victims of Terrorism Act" (2012-09-07).

## Published editions

Editions built with earlier profiles are not rewritten. The distribution layer
applies the same rule when it renders them, so the site and downloads carry the
words.
