"""Initialize/start a project-owned MySQL instance; never reconfigure system services."""
import argparse
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from groupmeet.db import connect

INSTANCE = ROOT / 'instance'
MYSQL = INSTANCE / 'mysql'
DATA = MYSQL / 'data'
PORT = 3307


def write_json(path, value):
    # Configuration contains generated credentials, so never echo its contents.
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)


def start_server(executable, init_file=None):
    temporary = MYSQL / 'tmp'
    temporary.mkdir(parents=True, exist_ok=True)
    args = [str(executable), '--no-defaults',
            '--basedir=' + executable.parent.parent.as_posix(),
            '--datadir=' + DATA.as_posix(), '--tmpdir=' + temporary.as_posix(), '--port=' + str(PORT),
            '--bind-address=127.0.0.1', '--character-set-server=utf8mb4',
            '--collation-server=utf8mb4_unicode_ci', '--explicit-defaults-for-timestamp',
            '--innodb-buffer-pool-size=64M', '--innodb-log-file-size=16M',
            '--max-connections=30', '--log-error=' + (MYSQL / 'server.log').as_posix(),
            '--pid-file=' + (MYSQL / 'server.pid').as_posix()]
    if init_file:
        args.append('--init-file=' + init_file.as_posix())
    return subprocess.Popen(args, cwd=ROOT, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)


def ensure_mysql():
    admin_path = INSTANCE / 'mysql-admin.json'
    if admin_path.exists():
        admin = json.loads(admin_path.read_text(encoding='utf-8'))
        try:
            connection = connect(admin)
            connection.close()
            print('项目 MySQL 已在运行（127.0.0.1:3307）。')
            return
        except Exception:
            pass
        settings = json.loads((INSTANCE / 'mysql-server.json').read_text(encoding='utf-8'))
        executable = Path(settings['mysqld'])
        init_file = MYSQL / 'bootstrap.sql'
        process = start_server(executable, init_file if init_file.exists() else None)
    else:
        executable = Path(os.environ.get('GROUPMEET_MYSQLD',
                          r'C:\Program Files\MySQL\MySQL Server 5.7\bin\mysqld.exe'))
        if not executable.is_file():
            raise RuntimeError('未找到 mysqld，请设置 GROUPMEET_MYSQLD，或按说明连接已有 MySQL。')
        with socket.socket() as port_check:
            if port_check.connect_ex(('127.0.0.1', PORT)) == 0:
                raise RuntimeError('3307 端口已被其他程序使用，请先按说明设置 MySQL 连接。')
        if DATA.exists() and any(DATA.iterdir()):
            raise RuntimeError('检测到已有未配置的数据目录，保留原数据并停止；请检查 instance/mysql。')
        MYSQL.mkdir(parents=True, exist_ok=True)
        DATA.mkdir(exist_ok=True)
        result = subprocess.run([str(executable), '--no-defaults', '--initialize-insecure',
            '--basedir=' + executable.parent.parent.as_posix(), '--datadir=' + DATA.as_posix(),
            '--innodb-log-file-size=16M', '--log-error=' + (MYSQL / 'initialize.log').as_posix()],
            cwd=ROOT, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        if result.returncode:
            raise RuntimeError('MySQL 初始化失败，详情见 instance/mysql/initialize.log；已有文件保留。')
        root_password, app_password = secrets.token_hex(24), secrets.token_hex(24)
        admin = dict(host='127.0.0.1', port=PORT, user='root', password=root_password, database='mysql')
        app = dict(host='127.0.0.1', port=PORT, user='groupmeet_app', password=app_password, database='groupmeet')
        init_file = MYSQL / 'bootstrap.sql'
        init_file.write_text(
            "ALTER USER 'root'@'localhost' IDENTIFIED BY '" + root_password + "';\n"
            "CREATE DATABASE IF NOT EXISTS groupmeet CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;\n"
            "CREATE USER IF NOT EXISTS 'groupmeet_app'@'localhost' IDENTIFIED BY '" + app_password + "';\n"
            "GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON groupmeet.* TO 'groupmeet_app'@'localhost';\n",
            encoding='ascii')
        write_json(INSTANCE / 'mysql-server.json', {'mysqld': str(executable), 'port': PORT})
        write_json(admin_path, admin)
        write_json(INSTANCE / 'mysql.json', app)
        process = start_server(executable, init_file)
    for attempt in range(40):
        try:
            connection = connect(admin)
            connection.close()
            if init_file.exists():
                init_file.unlink()
            print('项目 MySQL 已启动（127.0.0.1:3307），连接配置已保存在 instance/mysql.json。')
            return
        except Exception:
            if process.poll() is not None:
                break
            time.sleep(.5)
    raise RuntimeError('MySQL 未能启动或登录，请查看 instance/mysql/server.log。未更改系统 MySQL 服务。')


def stop_mysql():
    from groupmeet.mysql_config import read_config
    connection = connect(read_config(admin=True))
    try:
        with connection.cursor() as cursor:
            # Older Windows MySQL may return a GBK path tagged as UTF-8.
            # HEX keeps this check lossless before comparing the exact directory.
            cursor.execute('SELECT HEX(@@datadir) AS datadir')
            raw = bytes.fromhex(cursor.fetchone()['datadir'])
            directories = []
            for encoding in ('utf-8', 'mbcs') if os.name == 'nt' else ('utf-8',):
                try:
                    directories.append(os.path.normcase(str(Path(raw.decode(encoding)).resolve())))
                except UnicodeDecodeError:
                    pass
            if os.path.normcase(str(DATA.resolve())) not in directories:
                raise RuntimeError('连接的数据目录不是本项目实例，拒绝停止。')
            cursor.execute('SHUTDOWN')
    finally:
        connection.close()
    for _ in range(40):
        with socket.socket() as check:
            if check.connect_ex(('127.0.0.1', PORT)) != 0:
                print('项目 MySQL 已正常停止。')
                return
        time.sleep(.25)
    raise RuntimeError('已请求停止，请检查项目 MySQL 日志。')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stop', action='store_true', help='Stop only the project-owned MySQL instance')
    args = parser.parse_args()
    try:
        stop_mysql() if args.stop else ensure_mysql()
    except Exception as error:
        print(str(error), file=sys.stderr)
        sys.exit(1)
