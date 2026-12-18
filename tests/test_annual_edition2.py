import sqlite3
import unittest

from seed import annual_edition2 as second, sqlite_archive


def database():
    conn = sqlite3.connect(':memory:')
    conn.row_factory = sqlite3.Row
    conn.executescript(sqlite_archive.DDL)
    conn.execute('CREATE VIRTUAL TABLE archive_events_fts USING fts5(date UNINDEXED, category UNINDEXED, text)')
    conn.execute('PRAGMA foreign_keys=OFF')
    conn.execute("INSERT INTO sources_wikipedia(date,page,source_mode,source_sha256) VALUES('2030-01-01','p','wikitext','x')")
    conn.execute("INSERT INTO extraction_categories VALUES('2030-01-01',0,'Law','[]','[]',1,NULL)")
    conn.execute("INSERT INTO extraction_entries VALUES('2030-01-01',0,0,'event',1,'*','[0]',NULL,2,"
                 "'*A fine of {{GBP|5}} is set.','A fine of {{GBP|5}} is set.','[]','[]')")
    return conn


class SecondEditionTests(unittest.TestCase):
    def test_corrections_apply_and_reverse(self):
        conn = database()
        rows = second.corrections(conn)
        self.assertEqual([r[4] for r in rows], ['A fine of \u00a35 is set.'])
        second._set_text(conn, rows)
        self.assertEqual(conn.execute('SELECT text FROM archive_events_fts').fetchone()[0], rows[0][4])
        second._set_text(conn, [(r[0], r[1], r[2], r[4], r[3]) for r in rows])
        self.assertEqual(conn.execute('SELECT text FROM extraction_entries').fetchone()[0], rows[0][3])

    def test_drifted_locator_fails(self):
        with self.assertRaisesRegex(ValueError, 'drift'):
            second._set_text(database(), [('2030-01-01', 0, 0, 'other words', 'new')])

    def test_markdown_substitution_stays_in_its_entry(self):
        conn = database()
        rows = second.corrections(conn)
        old = second.yearbook.safe_text(rows[0][3])
        text = f'<a id="event-2030-01-01-0-0"></a>\n\n{old}\n\n### next\n{old}\n'
        result = second._blocks(text.encode(), conn, rows)
        head, tail = result.split('### next')
        self.assertIn('\u00a35', head)
        self.assertIn(old, tail)


if __name__ == '__main__':
    unittest.main()
