"""One-way, read-only SQLite import into an empty MySQL schema."""
from pathlib import Path
from contextlib import closing
import sqlite3

from .db import get_db, transaction

TABLES = ('users', 'meetings', 'invitations', 'reports', 'comments', 'tasks', 'task_updates', 'attachments')


def import_sqlite(source):
    path = Path(source).resolve(strict=True)
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)) as old:
        old.row_factory = sqlite3.Row
        old.execute('BEGIN')
        if old.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise ValueError('原 SQLite 数据库完整性检查未通过，未迁移。')
        if old.execute('PRAGMA foreign_key_check').fetchone():
            raise ValueError('原 SQLite 数据库存在外键错误，未迁移。')
        snapshots = {}
        for table in TABLES:
            ordering = 'meeting_id,user_id' if table == 'invitations' else 'id'
            snapshots[table] = [dict(row) for row in old.execute(f'SELECT * FROM {table} ORDER BY {ordering}')]
    with transaction() as db:
        if any(db.execute(f'SELECT 1 FROM {table} LIMIT 1').fetchone() for table in TABLES):
            raise ValueError('目标 MySQL 数据库已有业务记录，拒绝覆盖或重复导入。')
        for table, rows in snapshots.items():
            if not rows:
                continue
            columns = tuple(rows[0])
            fields = ','.join('`' + column + '`' for column in columns)
            placeholders = ','.join(['%s'] * len(columns))
            db.executemany(f'INSERT INTO {table} ({fields}) VALUES ({placeholders})',
                           [tuple(row[column] for column in columns) for row in rows])
        for table, expected in snapshots.items():
            ordering = 'meeting_id,user_id' if table == 'invitations' else 'id'
            actual = [dict(row) for row in db.execute(f'SELECT * FROM {table} ORDER BY {ordering}')]
            # MySQL native DATE/DATETIME values are normalized by the DB adapter.
            if actual != expected:
                raise ValueError(f'{table} 逐字段核对失败，迁移事务已回滚。')
    return {table: len(rows) for table, rows in snapshots.items()}
