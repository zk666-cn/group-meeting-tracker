"""Local simulation workspace. Reset switches generations, never deletes business data."""
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import threading

from flask import Flask, abort, redirect, render_template, request

from groupmeet import create_app
from groupmeet.db import connect, init_db
from groupmeet.mysql_config import read_config
from groupmeet.seed import seed_demo

CHANNELS = ((5011, '导师窗口'), (5012, '学生组织者窗口'), (5013, '学生窗口'))


class SimulationWorkspace:
    def __init__(self, directory, admin_config=None, port_base=5010):
        self.port_base = port_base
        self.channels = tuple((port_base + port - 5010, label) for port, label in CHANNELS)
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.admin = dict(admin_config or read_config(admin=True))
        self.lock = threading.RLock()
        self.apps = {}
        self.token = secrets.token_hex(32)
        manifest = self.directory / 'current.json'
        if manifest.exists():
            self.install(json.loads(manifest.read_text(encoding='utf-8')))
            with self.apps[self.channels[0][0]].app_context():
                init_db()
        else:
            self.reset('empty')

    def install(self, record):
        name = record['database']
        if not re.fullmatch(r'groupmeet_sim_[0-9a-f]{32}', name):
            raise ValueError('Invalid simulation database; business databases cannot be selected.')
        folder = self.directory / name
        folder.mkdir(exist_ok=True)
        apps = {}
        for port, label in self.channels:
            app = create_app({'MYSQL': dict(self.admin, database=name),
                'SECRET_KEY': record['secret'] + ':' + str(port),
                'SESSION_COOKIE_NAME': 'groupmeet_sim_' + str(port),
                'UPLOAD_FOLDER': str(folder / 'attachments'),
                'SIMULATION_INFO': {'channel': label, 'console_url': f'http://127.0.0.1:{self.port_base}/'}})
            apps[port] = app
        self.apps, self.record = apps, record

    def reset(self, mode):
        if mode not in {'empty', 'demo'}:
            raise ValueError('Invalid simulation mode')
        with self.lock:
            record = {'database': 'groupmeet_sim_' + secrets.token_hex(16),
                      'secret': secrets.token_hex(32), 'mode': mode}
            connection = connect(self.admin)
            try:
                with connection.cursor() as cursor:
                    # Name is generated here, not supplied by a request.
                    cursor.execute(f"CREATE DATABASE `{record['database']}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            finally:
                connection.close()
            previous_apps, previous_record = self.apps, getattr(self, 'record', None)
            try:
                self.install(record)
                with self.apps[self.channels[0][0]].app_context():
                    init_db()
                    if mode == 'demo':
                        seed_demo()
                        from werkzeug.security import generate_password_hash
                        from groupmeet.db import get_db
                        from groupmeet.students import INITIAL_PASSWORD, academic_year
                        for uid, no in [(2, '20260001'), (3, '20260002')]:
                            get_db().execute('UPDATE users SET username=%s,student_no=%s,entry_year=%s,study_level=%s,password_hash=%s WHERE id=%s',
                                (no, no, academic_year(), '硕士', generate_password_hash(INITIAL_PASSWORD), uid))
                temporary = self.directory / 'current.tmp'
                temporary.write_text(json.dumps(record), encoding='utf-8')
                os.replace(temporary, self.directory / 'current.json')
            except BaseException:
                self.apps, self.record = previous_apps, previous_record
                raise

    def channel(self, port):
        def dispatch(environ, start_response):
            # Finish requests before switching all three windows to a new generation.
            with self.lock:
                response = self.apps[port](environ, start_response)
                try:
                    return list(response)
                finally:
                    if hasattr(response, 'close'):
                        response.close()
        return dispatch

    def console(self):
        app = Flask(__name__, template_folder='templates')

        @app.before_request
        def local_only():
            if request.remote_addr not in {'127.0.0.1', '::1'} or request.host not in {f'127.0.0.1:{self.port_base}', f'localhost:{self.port_base}'}:
                abort(403)

        @app.get('/')
        def index():
            return render_template('simulation.html', token=self.token,
                                   record=self.record, channels=self.channels)

        @app.post('/reset')
        def reset():
            supplied = request.form.get('token', '')
            if not hmac.compare_digest(supplied.encode(), self.token.encode()):
                abort(400, '控制台页面已过期，请刷新后重试。')
            if request.form.get('confirmed') != 'yes' or request.form.get('mode') not in {'empty', 'demo'}:
                abort(400, '请确认模拟数据重置方式。')
            self.reset(request.form['mode'])
            return redirect('/')

        return app
