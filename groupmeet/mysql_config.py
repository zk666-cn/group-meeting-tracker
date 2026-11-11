import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read_config(admin=False):
    filename = 'mysql-admin.json' if admin else 'mysql.json'
    path = ROOT / 'instance' / filename
    if not admin:
        path = Path(os.environ.get('GROUPMEET_MYSQL_CONFIG', path))
    config = dict(host='127.0.0.1', port=3307, user='groupmeet_app', password='', database='groupmeet')
    if path.is_file():
        config.update(json.loads(path.read_text(encoding='utf-8-sig')))
    elif admin:
        raise RuntimeError('尚未配置本项目的 MySQL 管理连接，请先运行 tools/setup_mysql.py。')
    if not admin:
        for key in ('host', 'port', 'user', 'password', 'database'):
            override = os.environ.get('GROUPMEET_MYSQL_' + key.upper())
            if override is not None:
                config[key] = int(override) if key == 'port' else override
    return config
