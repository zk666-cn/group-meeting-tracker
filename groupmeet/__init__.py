import hmac
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import click
from flask import Flask, abort, flash, g, render_template, request, session

from .db import close_db, get_db, init_db
from .mysql_config import read_config

CST = timezone(timedelta(hours=8))


def now():
    return datetime.now(CST).replace(tzinfo=None).isoformat(timespec='seconds')


def today():
    return now()[:10]


def create_app(config=None):
    app = Flask(__name__, instance_relative_config=True)
    instance = Path(app.instance_path)
    instance.mkdir(parents=True, exist_ok=True)
    app.config.from_mapping(
        MYSQL=read_config(),
        UPLOAD_FOLDER=str(instance / 'attachments'),
        MAX_CONTENT_LENGTH=21 * 1024 * 1024,
        MAX_ATTACHMENT_BYTES=20 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        PERMANENT_SESSION_LIFETIME=timedelta(days=30),
        SESSION_REFRESH_EACH_REQUEST=False,
    )
    if config:
        app.config.update(config)
    if not app.config.get('SECRET_KEY'):
        key_file = instance / 'session.key'
        try:
            with key_file.open('x', encoding='ascii') as f:
                f.write(secrets.token_hex(32))
        except FileExistsError:
            pass
        app.config['SECRET_KEY'] = key_file.read_text(encoding='ascii').strip()
    Path(app.config['UPLOAD_FOLDER']).mkdir(parents=True, exist_ok=True)
    app.teardown_appcontext(close_db)

    @app.before_request
    def load_user_and_check_csrf():
        g.user = None
        if session.get('user_id'):
            g.user = get_db().execute("SELECT * FROM users WHERE id=%s AND (account_status='active' OR (role='student' AND account_status='suspended'))",
                                      (session['user_id'],)).fetchone()
            if g.user is None or session.get('auth_version', 0) != g.user['auth_version']:
                session.clear()
                g.user = None
            elif app.config.get('SIMULATION_IDENTITY'):
                from .simulation_identity import matches_window, mismatch_message
                if not matches_window(g.user):
                    session.clear()
                    g.user = None
                    flash(mismatch_message(), 'error')
        if request.method == 'POST' and not (app.config.get('SIMULATION_IDENTITY') and request.endpoint == 'simulation.login_exchange'):
            supplied = request.form.get('csrf_token', '')
            expected = session.get('csrf_token', '')
            if not expected or not hmac.compare_digest(supplied.encode('utf-8'), expected.encode('utf-8')):
                abort(400, '页面已过期，请刷新后重试。')

    def csrf_token():
        if 'csrf_token' not in session:
            session['csrf_token'] = secrets.token_hex(32)
        return session['csrf_token']

    @app.after_request
    def form_response(response):
        # fetch must not follow redirects and consume flash messages before navigation.
        if request.method == 'POST' and request.headers.get('X-Form-Submit') == 'fetch':
            if response.status_code in (302, 303):
                destination = response.headers['Location']
                if g.user is None and request.endpoint not in {'auth.login', 'auth.register', 'auth.logout'}:
                    response = app.json.response(error='登录已失效，请在新标签页登录后重试；本页内容仍保留。',
                                                 login_url=destination)
                    response.status_code = 401
                else:
                    response = app.json.response(redirect=destination)
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.context_processor
    def helpers():
        from .services import can_manage_meeting, overdue
        return dict(csrf_token=csrf_token, can_manage_meeting=can_manage_meeting,
                    overdue=overdue, today=today(),
                    meeting_labels={'draft': '草稿', 'collecting': '待排期',
                                    'published': '已发布', 'ended': '已结束', 'archived': '已归档', 'cancelled': '已取消'},
                    task_labels={'pending': '待处理', 'active': '进行中',
                                 'review': '待验收', 'done': '已完成'},
                    update_labels={'start': '开始处理', 'progress': '进展记录',
                                   'submit': '提交结果', 'return': '老师退回', 'approve': '验收通过'})

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(409)
    @app.errorhandler(413)
    def error_page(error):
        message = '上传内容过大，单个附件上限为 20 MiB。' if error.code == 413 else error.description
        from .ui import is_vue, csrf
        if is_vue():
            return app.json.response(error=message, csrf_token=csrf()), error.code
        return render_template('error.html', code=error.code, message=message), error.code

    from . import auth, meetings, reports, tasks, registration, students, discussion, affairs, planning, account, mentorship, research, directions, busy, notifications
    from . import timetable, recording, agenda, weekly
    for module in (auth, meetings, reports, tasks, registration, students, discussion, affairs, planning, account, mentorship, research, directions, busy, notifications, recording, agenda, weekly):
        app.register_blueprint(module.bp)

    from .ui import install
    install(app)

    @app.cli.command('init-db')
    def init_command():
        """Create missing tables without deleting existing data."""
        init_db()
        click.echo('数据库已初始化（已有数据保留）。')

    @app.cli.command('seed-demo')
    def seed_command():
        """Create demo accounts and two meetings in an empty database only."""
        from .seed import seed_demo
        init_db()
        if get_db().execute('SELECT 1 FROM users LIMIT 1').fetchone():
            raise click.ClickException('已有账号，未写入演示数据，避免覆盖现有记录。')
        seed_demo()
        click.echo('演示数据已创建。账号 teacher / organizer / student，密码均为 Demo12345!')

    @app.cli.command('migrate-sqlite')
    @click.argument('source', type=click.Path(exists=True, dir_okay=False))
    def migrate_command(source):
        """Import an old SQLite snapshot, preserving it and existing attachments."""
        from .migration import import_sqlite
        init_db()
        try:
            counts = import_sqlite(source)
        except (ValueError, OSError) as error:
            raise click.ClickException(str(error)) from error
        for table, count in counts.items():
            click.echo(f'{table}: {count} 条已迁移并逐字段核对')

    @app.cli.command('db-status')
    def status_command():
        """Show database identity and record counts, never connection secrets."""
        from .migration import TABLES
        row = get_db().execute('SELECT DATABASE() name, VERSION() version, @@port port').fetchone()
        click.echo(f"MySQL {row['version']} / {row['name']} / 端口 {row['port']}")
        for table in TABLES:
            count = get_db().execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
            click.echo(f'{table}: {count} 条记录')

    return app
