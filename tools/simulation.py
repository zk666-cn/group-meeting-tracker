"""One reusable simulation database per workspace; business data is never reset."""
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import threading
import time

from flask import Flask, abort, redirect, render_template, request, session, make_response
from werkzeug.security import check_password_hash

from groupmeet import create_app
from groupmeet.db import connect, init_db
from groupmeet.mysql_config import read_config
from groupmeet.seed import seed_demo

CHANNELS = ((5011, '大导师窗口'), (5014, '小导师窗口'), (5012, '博士生窗口'), (5013, '学生窗口'))
WINDOW_IDENTITIES = {1: 'primary', 2: 'doctoral', 3: 'student', 4: 'assistant'}


class SimulationWorkspace:
    def __init__(self, directory, admin_config=None, port_base=5010, initial_mode='empty'):
        self.port_base = port_base
        self.channels = tuple((port_base + port - 5010, label) for port, label in CHANNELS)
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True)
        self.admin = dict(admin_config or read_config(admin=True))
        self.lock = threading.RLock()
        self.apps = {}
        self.token = secrets.token_hex(32)
        self.login_tickets = {}
        manifest = self.directory / 'current.json'
        if manifest.exists():
            self.install(json.loads(manifest.read_text(encoding='utf-8')))
            with self.apps[self.channels[0][0]].app_context():
                init_db()
        else:
            self.reset(initial_mode)

    def install(self, record):
        self.login_tickets.clear()
        name = record['database']
        if not re.fullmatch(r'groupmeet_sim_[0-9a-f]{32}', name):
            raise ValueError('Invalid simulation database; business databases cannot be selected.')
        folder = self.directory / name
        if folder.resolve() != self.directory / name:
            raise ValueError('Simulation folder must not redirect to another location.')
        folder.mkdir(exist_ok=True)
        apps = {}
        for port, label in self.channels:
            app = create_app({'MYSQL': dict(self.admin, database=name),
                'SECRET_KEY': record['secret'] + ':' + str(port),
                'SESSION_COOKIE_NAME': 'groupmeet_sim_' + str(port),
                'SIMULATION_IDENTITY': WINDOW_IDENTITIES[port - self.port_base],
                'UPLOAD_FOLDER': str(folder / 'attachments'),
                'SIMULATION_INFO': {'channel': label, 'console_url': f'http://127.0.0.1:{self.port_base}/',
                                    'login_url': f'http://127.0.0.1:{self.port_base}/login'}})
            app.add_url_rule('/simulation-login', 'simulation.login_exchange', self.exchange_login, methods=['POST'])
            apps[port] = app
        self.apps, self.record = apps, record
        self.ready = not record.get('reset_pending', False)

    def persist(self, record):
        temporary = self.directory / 'current.tmp'
        temporary.write_text(json.dumps(record), encoding='utf-8')
        os.replace(temporary, self.directory / 'current.json')

    def owns_current(self):
        record = json.loads((self.directory / 'current.json').read_text(encoding='utf-8'))
        return record['database'] == self.record['database'] and record['secret'] == self.record['secret']

    def reset(self, mode):
        if mode not in {'empty', 'demo', 'semester'}:
            raise ValueError('Invalid simulation mode')
        with self.lock:
            existing = getattr(self, 'record', None)
            if existing and not self.owns_current():
                raise RuntimeError('模拟配置已被其他进程更新，请重启模拟服务。')
            name = existing['database'] if existing else 'groupmeet_sim_' + secrets.token_hex(16)
            if not re.fullmatch(r'groupmeet_sim_[0-9a-f]{32}', name):
                raise ValueError('Only this workspace simulation database may be reset.')
            target = self.directory / name / 'attachments'
            if target.resolve() != self.directory / name / 'attachments':
                raise ValueError('Refusing to clear redirected attachments.')
            target.resolve().relative_to(self.directory)
            record = {'database': name, 'secret': secrets.token_hex(32), 'mode': mode, 'reset_pending': True}
            connection = connect(self.admin)
            try:
                with connection.cursor() as cursor:
                    if not existing:
                        cursor.execute(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
                self.install(record)
                # Invalidate old cookies durably before clearing IDs that may be reused.
                self.persist(record)
                with self.apps[self.channels[0][0]].app_context():
                    init_db()
                    with connection.cursor() as cursor:
                        cursor.execute('SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s', (name,))
                        actual = {r['TABLE_NAME'] for r in cursor.fetchall()}
                        schema = Path(__file__).resolve().parents[1] / 'groupmeet' / 'schema.sql'
                        tables = re.findall(r'CREATE TABLE IF NOT EXISTS (\w+)', schema.read_text(encoding='utf-8'))
                        if actual != set(tables):
                            raise RuntimeError('模拟库包含未识别的数据表，停止重置。')
                        cursor.execute('SET FOREIGN_KEY_CHECKS=0')
                        try:
                            for table in tables:
                                cursor.execute(f'TRUNCATE TABLE `{name}`.`{table}`')
                        finally:
                            cursor.execute('SET FOREIGN_KEY_CHECKS=1')
                    if mode == 'demo':
                        seed_demo()
                        from werkzeug.security import generate_password_hash
                        from groupmeet.db import get_db
                        from groupmeet.students import INITIAL_PASSWORD, academic_year
                        for uid, no in [(2, '20260001'), (3, '20260002')]:
                            get_db().execute('UPDATE users SET username=%s,student_no=%s,entry_year=%s,study_level=%s,password_hash=%s WHERE id=%s',
                                (no, no, academic_year(), '硕士', generate_password_hash(INITIAL_PASSWORD), uid))
                        get_db().execute("INSERT INTO users (username,name,password_hash,role,mentor_type,college) VALUES (%s,%s,%s,'teacher','assistant','计算机科学与技术学院')",
                            ('assistant','何老师',generate_password_hash('Demo12345!')))
                        get_db().execute("UPDATE users SET academic_title='教授' WHERE id=1")
                        get_db().execute("UPDATE users SET academic_title='讲师' WHERE username='assistant'")
                        get_db().execute("UPDATE users SET study_level='博士' WHERE id=2")
                # Verify the resolved deletion target is exactly this workspace's attachments.
                target = self.directory / name / 'attachments'
                if target.resolve() != self.directory / name / 'attachments':
                    raise ValueError('Refusing to clear redirected attachments.')
                target.resolve().relative_to(self.directory)
                if target.exists():
                    shutil.rmtree(target)
                target.mkdir()
                if mode == 'semester':
                    from tools.semester_seed import seed_semester
                    with self.apps[self.channels[0][0]].app_context():
                        record['dataset'] = seed_semester()
                record['reset_pending'] = False
                self.persist(record)
                self.ready = True
            except BaseException:
                self.ready = False
                raise
            finally:
                connection.close()

    def channel(self, port):
        def dispatch(environ, start_response):
            # Finish requests before switching all three windows to a new generation.
            with self.lock:
                if not self.ready or not self.owns_current():
                    start_response('503 Service Unavailable', [('Content-Type', 'text/plain; charset=utf-8')])
                    return ['模拟重置未完成或配置已更新，请在控制台重试或重启模拟服务。'.encode('utf-8')]
                response = self.apps[port](environ, start_response)
                try:
                    return list(response)
                finally:
                    if hasattr(response, 'close'):
                        response.close()
        return dispatch

    def exchange_login(self):
        from flask import current_app
        from groupmeet.db import get_db
        from groupmeet.simulation_identity import matches_window
        with self.lock:
            item = self.login_tickets.pop(request.form.get('ticket', ''), None)
            if not item or item['expires'] < time.monotonic() or item['generation'] != self.record['secret']:
                abort(403, '登录凭据已失效，请返回统一登录页重试。')
            if current_app._get_current_object() is not self.apps[item['port']]:
                abort(403, '登录窗口不匹配，请返回统一登录页重试。')
            user = get_db().execute('SELECT * FROM users WHERE id=%s', (item['uid'],)).fetchone()
            if not user or user['auth_version'] != item['version'] or not self.login_allowed(user) or not matches_window(user):
                abort(403, '账号状态已改变，请重新登录。')
            session.clear()
            session['user_id'], session['auth_version'] = user['id'], user['auth_version']
            session.permanent = item['remember']
            response = redirect('/', code=303)
            response.headers['Cache-Control'] = 'no-store'
            response.headers['Referrer-Policy'] = 'no-referrer'
            return response

    @staticmethod
    def login_allowed(user):
        return user['account_status'] == 'active' or (user['role'] == 'student' and user['account_status'] == 'suspended')

    def console(self):
        app = Flask(__name__, template_folder='templates')

        @app.before_request
        def local_only():
            if request.remote_addr not in {'127.0.0.1', '::1'} or request.host not in {f'127.0.0.1:{self.port_base}', f'localhost:{self.port_base}'}:
                abort(403)

        @app.get('/')
        def index():
            return render_template('simulation.html', token=self.token,
                                   record=self.record, channels=self.channels, ready=self.ready)

        @app.route('/login', methods=['GET', 'POST'])
        def login():
            error = None
            username = request.form.get('username', '').strip()
            status = 200
            if request.method == 'POST':
                if not hmac.compare_digest(request.form.get('token', '').encode(), self.token.encode()):
                    abort(400, '登录页面已过期，请刷新后重试。')
                from groupmeet.db import get_db
                with self.lock:
                    if not self.ready or not self.owns_current():
                        abort(503, '模拟环境暂不可用，请检查控制台。')
                    with self.apps[self.port_base + 1].app_context():
                        user = get_db().execute('SELECT * FROM users WHERE username=%s', (username,)).fetchone()
                    if user and self.login_allowed(user) and check_password_hash(user['password_hash'], request.form.get('password', '')):
                        offset = (1 if user['mentor_type'] == 'primary' else 4) if user['role'] == 'teacher' else (2 if user['study_level'] == '博士' else 3)
                        port = self.port_base + offset
                        self.login_tickets = {key: value for key, value in self.login_tickets.items() if value['expires'] >= time.monotonic()}
                        ticket = secrets.token_urlsafe(32)
                        self.login_tickets[ticket] = dict(uid=user['id'], version=user['auth_version'], port=port,
                            expires=time.monotonic()+60, generation=self.record['secret'], remember=request.form.get('remember')=='yes')
                        response = make_response(render_template('simulation_handoff.html', ticket=ticket, port=port))
                        response.headers['Cache-Control'] = 'no-store'
                        response.headers['Referrer-Policy'] = 'no-referrer'
                        return response
                    error, status = '账号或密码不正确，请重新输入。', 400
            response = make_response(render_template('simulation_login.html', token=self.token, error=error,
                username=username, base=self.port_base), status)
            response.headers['Cache-Control'] = 'no-store'
            return response

        @app.post('/reset')
        def reset():
            supplied = request.form.get('token', '')
            if not hmac.compare_digest(supplied.encode(), self.token.encode()):
                abort(400, '控制台页面已过期，请刷新后重试。')
            if request.form.get('confirmed') != 'yes' or request.form.get('mode') not in {'empty', 'demo', 'semester'}:
                abort(400, '请确认模拟数据重置方式。')
            self.reset(request.form['mode'])
            return redirect('/')

        return app
