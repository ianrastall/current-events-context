"""Annual profile 1.6: entry text keeps sentence link labels and renders templates.

    python -m seed.annual_linktext build 2005 --output provisional/2005-series.sqlite
    python -m seed.annual_linktext prepare|retire|render|verify <database>

Also the dispatcher for every annual edition: other profiles go to
seed.annual_edition2 unchanged. A 1.6 edition is published once, already in
plain text; it is never upgraded with annual_edition2.
"""
from contextlib import closing
import importlib.util
from pathlib import Path

from seed import annual_archive as annual, annual_continuations, annual_edition2, linktext

_spec = importlib.util.spec_from_file_location('seed._annual_linktext_continuations', Path(annual_continuations.__file__))
_base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_base)
VERSION = 'annual-series-1.6'
_engine = _base._engine
# continuations -> labels -> unverified -> colon -> legacy. The unverified layer
# keeps its 1.3 version: it names the unchanged publication toolchain.
_labels = _base._base
_colon = _labels._base._base
for _layer in (_base, _labels, _colon, _colon._base, _engine):
    _layer.VERSION = VERSION
_engine.INPUTS = (*_engine.INPUTS, 'seed/annual_linktext.py', 'seed/linktext.py',
                  'seed/plaintext.py', 'reference/schema/ANNUAL_LINKTEXT.md')
_make = _engine.make_profile

_OLD_NOTE = (b'Template display uses explicit original arguments without calculated conversions, live expansion '
             b'or inferred links. Unsupported template markup and source reliability tags remain visible. ')
_NEW_NOTE = (b'Entry text keeps external-link labels that are part of a sentence and shows template arguments as '
             b'plain text, without calculated conversions or live expansion; maintenance and reliability tags are '
             b'left out of the text. The exact source line is retained in the database. ')


def make_profile(config, day, meta, payload, legacy, overrides=None):
    doc = _make(config, day, meta, payload, legacy, overrides)
    wikitext = meta['source_mode'] == 'wikitext'
    for category in doc['categories']:
        for entry in category['entries']:
            text = linktext.entry_text(entry, wikitext=wikitext)[0]
            if text:
                entry['text'] = text
    return doc


_engine.make_profile = make_profile
build = _engine.build


def selected(conn):
    return _engine.selected_profile(conn) == VERSION


def verify(conn, *, complete=True):
    if selected(conn):
        return _base.verify(conn, complete=complete)
    return annual_edition2.verify(conn, complete=complete)


def render(conn, digest):
    if not selected(conn):
        return annual_edition2.render(conn, digest)
    payload = _base.render(conn, digest)
    if payload.count(_OLD_NOTE) != 1:
        raise ValueError('Link-text renderer boundary drift')
    return payload.replace(_OLD_NOTE, _NEW_NOTE)


def _is_selected(database):
    with closing(annual.connect(database, readonly=True)) as conn:
        return selected(conn)


def prepare(database, root=annual.ROOT):
    return (_base if _is_selected(database) else annual_continuations).prepare(database, root)


def retire(database, root=annual.ROOT):
    return (_base if _is_selected(database) else annual_continuations).retire(database, root)


_engine.verify = verify
_engine.render = render
_engine.prepare = prepare
_engine.retire = retire
if __name__ == '__main__':
    _engine.main()
