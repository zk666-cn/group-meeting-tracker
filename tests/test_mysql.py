from concurrent.futures import ThreadPoolExecutor
import hashlib
from pathlib import Path
import sqlite3
from threading import Barrier

from groupmeet.db import get_db, pymysql, transaction
from groupmeet.migration import TABLES, import_sqlite
from tests.test_workflow import MySQLWorkflowFixture


class MySQLSpecificTests(MySQLWorkflowFixture):
    def make_source_and_empty_target(self):
        source = Path(self.temp.name) / 'legacy.sqlite3'
        old = sqlite3.connect(source)
        try:
            for table in TABLES:
                rows = get_db().execute(f'SELECT * FROM {table}').fetchall()
                columns = [row['Field'] for row in get_db().execute(f'SHOW COLUMNS FROM {table}')]
                fields = ','.join('"' + col + '"' for col in columns)
                old.execute(f'CREATE TABLE {table} ({fields})')
                if rows:
                    placeholders = ','.join('?' for col in columns)
                    old.executemany(f'INSERT INTO {table} VALUES ({placeholders})',
                                    [tuple(row[col] for col in columns) for row in rows])
            old.commit()
        finally:
            old.close()
        with transaction() as db:
            for table in reversed(TABLES):
                db.execute(f'DELETE FROM {table}')
        return source

    def test_real_mysql_storage_identity_and_foreign_keys(self):
        identity = get_db().execute('SELECT DATABASE() db,VERSION() version,@@port port').fetchone()
        self.assertEqual(identity['db'], self.database_name)
        engines = get_db().execute('''SELECT ENGINE FROM information_schema.TABLES
            WHERE TABLE_SCHEMA=%s''', (self.database_name,)).fetchall()
        self.assertEqual(len(engines), 21)
        self.assertTrue(all(row['ENGINE'] == 'InnoDB' for row in engines))
        with self.assertRaises(pymysql.IntegrityError):
            get_db().execute('INSERT INTO invitations VALUES (999999,3,0,0,0)')

    def test_migration_preserves_all_fields_and_refuses_overwrite(self):
        source = self.make_source_and_empty_target()
        original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        counts = import_sqlite(source)
        self.assertEqual(counts, dict(users=3,meetings=2,invitations=6,reports=1,
                                     comments=1,tasks=2,task_updates=2,attachments=0))
        self.assertEqual(get_db().execute('SELECT title FROM reports WHERE id=1').fetchone()[0], '基线模型与对照实验进展')
        with self.assertRaises(ValueError):
            import_sqlite(source)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM users').fetchone()[0],3)
        self.assertEqual(hashlib.sha256(source.read_bytes()).hexdigest(), original_hash)

    def test_failed_migration_rolls_back_all_imported_rows(self):
        source = self.make_source_and_empty_target()
        old = sqlite3.connect(source)
        try:
            old.execute('UPDATE reports SET author_id=999999 WHERE id=1')
            old.commit()
        finally:
            old.close()
        with self.assertRaises(pymysql.IntegrityError):
            import_sqlite(source)
        for table in TABLES:
            self.assertEqual(get_db().execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0],0)

    def test_concurrent_teachers_cannot_review_same_submission_twice(self):
        submission = get_db().execute("SELECT id FROM task_updates WHERE task_id=1 AND kind='submit'").fetchone()[0]
        barrier = Barrier(2)

        def review_from_separate_session():
            with self.app.test_client() as client:
                client.get('/login')
                with client.session_transaction() as session:
                    token = session['csrf_token']
                client.post('/login',data=dict(username='teacher',password='Demo12345!',csrf_token=token))
                client.get('/tasks/1')
                with client.session_transaction() as session:
                    token = session['csrf_token']
                barrier.wait(timeout=10)
                return client.post('/tasks/1/review',data=dict(decision='approve',body='并发验收',
                    submission_id=str(submission),csrf_token=token)).status_code

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [executor.submit(review_from_separate_session) for _ in range(2)]
            codes = [future.result(timeout=20) for future in futures]
        self.assertEqual(sorted(codes), [302,409])
        self.assertEqual(get_db().execute("SELECT COUNT(*) FROM task_updates WHERE submission_id=%s", (submission,)).fetchone()[0],1)
        self.assertEqual(get_db().execute('SELECT status FROM tasks WHERE id=1').fetchone()[0], 'done')
