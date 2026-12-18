"""Second annual editions: the verified first edition plus recorded text corrections.

A second edition changes only the projected `text` of entries (and the search
index built from it). Every change is stored with its previous value, so the
first edition is recovered exactly and verified by its own frozen verifier.

    python -m seed.annual_edition2 verify 2025/2025.sqlite
    python -m seed.annual_edition2 upgrade 2025/2025.sqlite
"""
from __future__ import annotations

import argparse
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile

from seed import annual_access, annual_archive as annual, annual_continuations, yearbook
from seed.plaintext import entry_text

VERSION = 'annual-edition-2.0'
PUBLISHED_ON = '2026-12-18'
ROLE = 'edition_correction'
TABLE = 'edition_corrections'
PREFIX = f'publication/implementation/{VERSION}/'
INPUTS = ('seed/plaintext.py', 'seed/annual_edition2.py', 'reference/schema/ANNUAL_EDITION2.md')
FTS = 'archive_events_fts'


def record_path(year):
    return f'publication/{year}-edition-2.json'


def edition(conn):
    """1 or 2."""
    found = conn.execute('SELECT count(*) FROM archive_inputs WHERE role=?', (ROLE,)).fetchone()[0]
    return 2 if found else 1


def record(conn):
    year = conn.execute("SELECT value FROM archive_metadata WHERE key='year'").fetchone()[0]
    return json.loads(annual.input_bytes(conn, record_path(year)))


def corrections(conn):
    """Deterministic (date, category_ord, ord, old, new) rows for a first edition."""
    modes = {r[0]: r[1] for r in conn.execute('SELECT date,source_mode FROM sources_wikipedia')}
    rows = []
    for row in conn.execute('SELECT date,category_ord,ord,raw,text FROM extraction_entries ORDER BY date,category_ord,ord'):
        date, category, order, raw, old = tuple(row)
        new = entry_text({'raw': raw, 'text': old, 'links': []}, wikitext=modes[date] == 'wikitext')[0]
        if new and new != old:
            rows.append((date, category, order, old, new))
    return rows


def _set_text(conn, rows):
    """rows: (date, category_ord, ord, expected, replacement)."""
    for date, category, order, expected, replacement in rows:
        done = conn.execute('UPDATE extraction_entries SET text=? WHERE date=? AND category_ord=? AND ord=? AND text=?',
                            (replacement, date, category, order, expected)).rowcount
        if done != 1:
            raise ValueError(f'Correction locator drift: {date} {category}-{order}')
    conn.execute(f'DELETE FROM {FTS}')
    conn.execute(f"INSERT INTO {FTS}(date,category,text) "
                 "SELECT e.date,c.name,e.text FROM extraction_entries e JOIN extraction_categories c "
                 "ON c.date=e.date AND c.ord=e.category_ord WHERE e.role='event' "
                 "ORDER BY e.date,e.category_ord,e.ord")


def logical_hash(conn):
    """Content of every table, independent of page layout and index internals."""
    digest = hashlib.sha256()
    names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
             if not r[0].startswith(('sqlite_', FTS + '_', 'synthesis_events_fts_')) and r[0] != TABLE]
    for name in names:
        columns = [r[1] for r in conn.execute(f'PRAGMA table_info("{name}")')]
        rows = sorted(repr(tuple(r)) for r in conn.execute(
            f'SELECT {",".join(chr(34) + c + chr(34) for c in columns)} FROM "{name}"'))
        digest.update(repr((name, columns, rows)).encode('utf-8'))
    return digest.hexdigest()


@contextmanager
def _copy(conn):
    """A writable temporary copy of a database."""
    with tempfile.TemporaryDirectory(prefix='edition2-') as folder:
        path = Path(folder) / 'copy.sqlite'
        with closing(sqlite3.connect(path)) as target:
            conn.backup(target)
        with closing(annual.connect(path)) as copy:
            yield copy


def _restore(copy):
    """Turn a second-edition copy back into its first edition."""
    rows = [(r[0], r[1], r[2], r[4], r[3]) for r in copy.execute(f'SELECT * FROM {TABLE}')]
    with copy:
        _set_text(copy, rows)
        copy.execute(f'DROP TABLE {TABLE}')
        added = [r[0] for r in copy.execute(
            'SELECT sha256 FROM archive_inputs WHERE role=? OR path LIKE ?', (ROLE, PREFIX + '%'))]
        copy.execute('DELETE FROM archive_inputs WHERE role=? OR path LIKE ?', (ROLE, PREFIX + '%'))
        for key in added:
            copy.execute('DELETE FROM archive_blobs WHERE sha256=? AND sha256 NOT IN (SELECT sha256 FROM archive_inputs)', (key,))


@contextmanager
def first_edition(conn):
    """The verified first edition behind any annual connection."""
    if edition(conn) == 1:
        yield conn
        return
    info = record(conn)
    for name in INPUTS:
        if annual.input_bytes(conn, PREFIX + name) != (annual.ROOT / name).read_bytes():
            raise ValueError(f'Second edition implementation drift: {name}')
    stored = [tuple(r) for r in conn.execute(f'SELECT * FROM {TABLE} ORDER BY date,category_ord,ord')]
    with _copy(conn) as copy:
        _restore(copy)
        if logical_hash(copy) != info['first_edition']['logical_sha256']:
            raise ValueError('Second edition does not recover the first edition')
        if corrections(copy) != stored or len(stored) != info['corrections']:
            raise ValueError('Recorded corrections differ from the deterministic projection')
        # Apply them to a second copy: the published tables must hold nothing else.
        with _copy(copy) as again:
            with again:
                _set_text(again, stored)
            expected = logical_hash(again)
        with _copy(conn) as actual:
            with actual:
                actual.execute('DELETE FROM archive_inputs WHERE role=? OR path LIKE ?', (ROLE, PREFIX + '%'))
                actual.execute('DELETE FROM archive_blobs WHERE sha256 NOT IN (SELECT sha256 FROM archive_inputs)')
            if logical_hash(actual) != expected:
                raise ValueError('Second edition contains unrecorded changes')
        yield copy


def verify(conn, *, complete=True):
    with first_edition(conn) as first:
        report = annual_continuations.verify(first, complete=complete)
        if edition(conn) == 2:
            report = dict(report, edition=2, corrections=record(conn)['corrections'])
    return report


def _blocks(payload, conn, rows):
    """Substitute corrected wording inside each entry's Markdown block."""
    changed = {(r[0], r[1], r[2]): (r[3], r[4]) for r in rows}
    entries = {}
    for row in conn.execute('SELECT date,category_ord,ord,role,source_path_json,parent_path_json,line FROM extraction_entries'):
        entries[(row[0], row[1], row[4])] = tuple(row)
    by_key = {(v[0], v[1], v[2]): v for v in entries.values()}
    text = payload.decode('utf-8')

    def replace(block, keys):
        for key in keys:
            if key in changed:
                old, new = changed[key]
                block = block.replace(yearbook.safe_text(old), yearbook.safe_text(new))
        return block

    parts = text.split('<a id="event-')
    for index in range(1, len(parts)):
        ident = parts[index].split('"', 1)[0]
        day, category, order = ident[:10], *map(int, ident[11:].split('-'))
        keys, node = [(day, category, order)], by_key[(day, category, order)]
        while node[5] is not None:
            node = entries[(day, category, node[5])]
            keys.append((node[0], node[1], node[2]))
        # The block ends at the next heading; later headings are not this entry's.
        body, mark, rest = parts[index].partition('\n###')
        parts[index] = replace(body, keys) + mark + rest
    text = '<a id="event-'.join(parts)
    # Topic-header citation notes (some profiles) sit outside entry blocks.
    lines = text.split('\n')
    topic_lines = {(v[0], v[6]): (v[0], v[1], v[2]) for v in by_key.values() if v[3] != 'event'}
    for index, line in enumerate(lines):
        if line.startswith('- ') and ', source line ' in line:
            day, _, tail = line[2:].partition(', source line ')
            number = tail.split(':', 1)[0]
            if number.isdigit() and (day, int(number)) in topic_lines:
                lines[index] = replace(line, [topic_lines[(day, int(number))]])
    return '\n'.join(lines)


def render(conn, digest):
    if edition(conn) == 1:
        return annual_continuations.render(conn, digest)
    info = record(conn)
    rows = [tuple(r) for r in conn.execute(f'SELECT * FROM {TABLE} ORDER BY date,category_ord,ord')]
    with first_edition(conn) as first:
        original = annual_continuations.render(first, info['first_edition']['database_sha256'])
        if annual.digest(original) != info['first_edition']['markdown_sha256']:
            raise ValueError('First edition Markdown does not reproduce')
        text = _blocks(original, first, rows)
    old_digest = info['first_edition']['database_sha256']
    if old_digest not in text or text.count('## Contents') < 1:
        raise ValueError('Unexpected first edition front matter')
    note = (f"**Second edition, {info['published_on']}.** {info['corrections']:,} source entries have wiki "
            "template markup rendered as plain text, restoring words and symbols that the first edition "
            "lost inside link labels and italics. Every change is recorded in the database table "
            f"`{TABLE}`, with the previous wording. No fact, source or review was altered. "
            f"First edition database SHA-256: `{old_digest}`.")
    text = text.replace(old_digest, digest).replace('## Contents', note + '\n\n## Contents', 1)
    # The note quotes the first edition's digest, which the replacement must not touch.
    text = text.replace(f"First edition database SHA-256: `{digest}`", f"First edition database SHA-256: `{old_digest}`")
    return text.encode('utf-8')


def upgrade(database, root=annual.ROOT):
    """Replace a first-edition pair with its second edition, atomically per file."""
    database = Path(database)
    markdown = database.with_suffix('.md')
    with closing(annual.connect(database, readonly=True)) as conn:
        if edition(conn) == 2:
            return verify(conn)
        publication = annual_access.publication(conn)
        if publication is None:
            raise ValueError('Only published editions can receive a second edition')
        first_digest = annual.digest(database.read_bytes())
        first_markdown = annual_continuations.render(conn, first_digest)  # full frozen verification
        if markdown.read_bytes() != first_markdown:
            raise ValueError('Published Markdown differs from its database')
        rows = corrections(conn)
        year = publication['year']
        info = {'contract': VERSION, 'year': year, 'published_on': PUBLISHED_ON, 'corrections': len(rows),
                'first_edition': {'database_sha256': first_digest,
                                  'markdown_sha256': annual.digest(first_markdown),
                                  'logical_sha256': logical_hash(conn)}}
    fd, name = tempfile.mkstemp(prefix='.edition2-', suffix='.sqlite', dir=database.parent)
    os.close(fd)
    staged = Path(name)
    try:
        shutil.copyfile(database, staged)
        with closing(annual.connect(staged)) as conn:
            with conn:
                conn.execute(f'CREATE TABLE {TABLE} (date TEXT NOT NULL, category_ord INTEGER NOT NULL, '
                             'ord INTEGER NOT NULL, previous_text TEXT NOT NULL, text TEXT NOT NULL, '
                             'PRIMARY KEY (date, category_ord, ord))')
                conn.executemany(f'INSERT INTO {TABLE} VALUES(?,?,?,?,?)', rows)
                _set_text(conn, rows)
                for source in INPUTS:
                    annual.put_input(conn, PREFIX + source, (annual.ROOT / source).read_bytes(),
                                     'publication_implementation')
                annual.put_input(conn, record_path(year), annual.encoded(info), ROLE, media_type='application/json')
            conn.execute('VACUUM')
        with closing(annual.connect(staged, readonly=True)) as conn:
            payload = render(conn, annual.digest(staged.read_bytes()))
        os.replace(staged, database)
        markdown.write_bytes(payload)
    finally:
        staged.unlink(missing_ok=True)
    return {'year': year, 'edition': 2, 'corrections': len(rows),
            'database_sha256': annual.digest(database.read_bytes()), 'markdown_sha256': annual.digest(payload)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('command', choices=('upgrade', 'verify', 'render'))
    parser.add_argument('database', type=Path)
    args = parser.parse_args(argv)
    if args.command == 'upgrade':
        result = upgrade(args.database)
    else:
        with closing(annual.connect(args.database, readonly=True)) as conn:
            if args.command == 'render':
                payload = render(conn, annual.digest(args.database.read_bytes()))
                args.database.with_suffix('.md').write_bytes(payload)
                result = {'markdown_sha256': annual.digest(payload)}
            else:
                result = verify(conn)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
