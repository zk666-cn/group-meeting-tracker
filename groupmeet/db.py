import sys
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

from flask import current_app, g

try:
    import pymysql
except ModuleNotFoundError:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / '.vendor'))
    import pymysql


class Row(dict):
    """Named fields for views, optional positional access for scalar queries."""
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)


def _value(value):
    if isinstance(value, datetime):
        return value.isoformat(timespec='seconds')
    if isinstance(value, date):
        return value.isoformat()
    return value


class Result:
    def __init__(self, cursor):
        self.lastrowid = cursor.lastrowid
        self.rowcount = cursor.rowcount
        self.rows = [Row((key, _value(value)) for key, value in row.items())
                     for row in cursor.fetchall()] if cursor.description else []
        self.position = 0

    def fetchone(self):
        if self.position >= len(self.rows):
            return None
        row = self.rows[self.position]
        self.position += 1
        return row

    def fetchall(self):
        remaining = self.rows[self.position:]
        self.position = len(self.rows)
        return remaining

    def __iter__(self):
        while (row := self.fetchone()) is not None:
            yield row


def connect(config):
    connection = pymysql.connect(**config, charset='utf8mb4', autocommit=True,
                                 cursorclass=pymysql.cursors.DictCursor,
                                 connect_timeout=5, read_timeout=15, write_timeout=15)
    with connection.cursor() as cursor:
        cursor.execute("SET SESSION time_zone = '+08:00'")
        cursor.execute('SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED')
        cursor.execute("SET SESSION sql_mode = 'STRICT_TRANS_TABLES,NO_ENGINE_SUBSTITUTION'")
    return connection


class Database:
    def __init__(self, config):
        self.connection = connect(config)

    def execute(self, sql, parameters=None):
        with self.connection.cursor() as cursor:
            cursor.execute(sql, parameters)
            return Result(cursor)

    def executemany(self, sql, rows):
        with self.connection.cursor() as cursor:
            cursor.executemany(sql, rows)
            return Result(cursor)

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()


def get_db():
    if 'db' not in g:
        g.db = Database(current_app.config['MYSQL'])
    return g.db


def close_db(error=None):
    db = g.pop('db', None)
    if db is not None:
        db.close()


@contextmanager
def transaction(lock=None):
    """Lock the business record before checking its state and related writes."""
    db = get_db()
    db.connection.begin()
    try:
        if lock:
            table, record_id = lock
            if table not in {'meetings', 'tasks'}:
                raise ValueError('Unsupported row-lock target')
            db.execute(f'SELECT id FROM {table} WHERE id=%s FOR UPDATE', (record_id,))
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise


def init_db():
    with current_app.open_resource('schema.sql') as schema:
        sql = schema.read().decode('utf-8-sig')
    for statement in sql.split(';'):
        if statement.strip():
            get_db().execute(statement)

    # Incremental upgrade of the existing users table; never rebuild business data.
    columns = {r['Field'] for r in get_db().execute('SHOW COLUMNS FROM users')}
    additions = {
        'student_no': 'VARCHAR(32) COLLATE utf8mb4_bin NULL UNIQUE',
        'entry_year': 'INT NULL', 'study_level': 'VARCHAR(12) NULL',
        'account_status': "VARCHAR(12) NOT NULL DEFAULT 'active'",
        'master_organizer': 'TINYINT NOT NULL DEFAULT 0',
        'auth_version': 'INT NOT NULL DEFAULT 0',
        'mentor_type': "ENUM('primary','assistant') NOT NULL DEFAULT 'primary'",
        'academic_title': 'VARCHAR(16) NULL',
        'college': 'VARCHAR(120) NULL', 'degree_type': 'VARCHAR(16) NULL',
        'major': "VARCHAR(120) NOT NULL DEFAULT ''", 'major_field': "VARCHAR(120) NOT NULL DEFAULT ''",
    }
    for name, definition in additions.items():
        if name not in columns:
            get_db().execute(f'ALTER TABLE users ADD COLUMN `{name}` {definition}')

    if 'group_name' not in {r['Field'] for r in get_db().execute('SHOW COLUMNS FROM registration_settings')}:
        get_db().execute('ALTER TABLE registration_settings ADD COLUMN group_name VARCHAR(80) NULL')
    for table in ('users', 'meetings'):
        if 'direction_id' not in {r['Field'] for r in get_db().execute(f'SHOW COLUMNS FROM {table}')}:
            get_db().execute(f'ALTER TABLE {table} ADD COLUMN direction_id INT NULL, ADD FOREIGN KEY (direction_id) REFERENCES research_directions(id)')
    meeting_columns={r['Field'] for r in get_db().execute('SHOW COLUMNS FROM meetings')}
    for name,definition in [('meeting_type','VARCHAR(16) NULL'),('direction_ids_json','TEXT NULL')]:
        if name not in meeting_columns:get_db().execute(f'ALTER TABLE meetings ADD COLUMN {name} {definition}')

    if 'publisher_id' not in meeting_columns:
        get_db().execute('ALTER TABLE meetings ADD COLUMN publisher_id INT NULL, ADD CONSTRAINT fk_meeting_publisher FOREIGN KEY (publisher_id) REFERENCES users(id)')
    if 'recorder_id' not in meeting_columns:
        get_db().execute('ALTER TABLE meetings ADD COLUMN recorder_id INT NULL, ADD CONSTRAINT fk_meeting_recorder FOREIGN KEY (recorder_id) REFERENCES users(id)')
        # One-time default for current legacy meetings; never rewrite archived history.
        get_db().execute("""UPDATE meetings m JOIN users u ON u.id=m.organizer_id
            JOIN invitations i ON i.meeting_id=m.id AND i.user_id=u.id
            SET m.recorder_id=u.id WHERE m.status!='archived' AND u.role='student'
            AND u.study_level='博士' AND u.account_status='active'""")

    if 'weekly_template_id' not in meeting_columns:
        get_db().execute("""ALTER TABLE meetings ADD COLUMN weekly_template_id INT NULL,
            ADD COLUMN occurrence_date DATE NULL, ADD UNIQUE KEY weekly_occurrence (weekly_template_id,occurrence_date),
            ADD FOREIGN KEY (weekly_template_id) REFERENCES weekly_templates(id)""")
    status = next(row['Type'] for row in get_db().execute('SHOW COLUMNS FROM meetings') if row['Field']=='status')
    if "'cancelled'" not in status:
        get_db().execute("ALTER TABLE meetings MODIFY status ENUM('draft','collecting','published','ended','archived','cancelled') NOT NULL")
    if 'deleted_at' not in {row['Field'] for row in get_db().execute('SHOW COLUMNS FROM notifications')}:
        get_db().execute('ALTER TABLE notifications ADD COLUMN deleted_at DATETIME NULL')
