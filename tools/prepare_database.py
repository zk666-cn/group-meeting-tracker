"""Initialize missing tables; preserve existing records; import legacy data once."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from groupmeet import create_app
from groupmeet.db import get_db, init_db
from groupmeet.migration import import_sqlite
from groupmeet.seed import seed_demo

with create_app().app_context():
    init_db()
    if get_db().execute('SELECT 1 FROM users LIMIT 1').fetchone():
        print('MySQL 已有账号和数据，保留现有记录。')
    elif (ROOT / 'instance' / 'groupmeet.sqlite3').is_file():
        counts = import_sqlite(ROOT / 'instance' / 'groupmeet.sqlite3')
        print(f"原数据已迁移并核对：{counts['users']} 个账号，{counts['meetings']} 场组会。")
    else:
        print('空数据库已准备好，请打开 /register 初始化课题组并注册首位导师。演示数据需另行执行 seed-demo。')
