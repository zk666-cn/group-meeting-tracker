"""Vue page data and shell. Existing write handlers remain the source of truth."""
import secrets
from pathlib import Path

from flask import current_app, g, get_flashed_messages, jsonify, render_template, request, send_file, session

from . import today


def is_vue():
    return request.path.startswith('/api/') or request.headers.get('X-Client') == 'vue'


def csrf():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_hex(32)
    return session['csrf_token']


def public_user():
    if g.user is None:
        return None
    from .mentorship import is_student_mentor, can_organize
    return {**{k:g.user[k] for k in ('id','username','name','role','account_status','study_level','direction_id','mentor_type','academic_title')},
            'is_student_mentor':is_student_mentor(g.user),'can_create_meeting':can_organize(g.user)}


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items() if k not in {'password_hash', 'stored_name'}}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    return value


def page(template, **context):
    if not is_vue():
        return render_template(template, **context)
    # The meeting roster may disclose submission status, never private report text.
    if template == 'meeting.html':
        from .services import can_read_report, can_manage_meeting
        context['reports'] = [{**{k: r[k] for k in (
            'id', 'title', 'author_id', 'author_name', 'updated_at', 'shared')},
            'can_read': can_read_report(g.user, r)} for r in context['reports']]
        context['own'] = context['own']['id'] if context['own'] else None
        context['can_manage'] = can_manage_meeting(g.user['id'], context['meeting']['id'])
    return jsonify(page=template.removesuffix('.html'), data=clean(context), user=public_user(),
                   csrf_token=csrf(), today=today(), messages=get_flashed_messages(with_categories=True))


def install(app):
    @app.get('/favicon.ico')
    def favicon():
        # A parallel first-visit favicon 404 must not create a second CSRF session.
        return send_file(Path(app.static_folder) / 'images' / 'gzu-logo-red.png',
                         mimetype='image/png', max_age=86400)

    aliases = {
        '/api/notifications': 'notifications.index',
        '/api/meetings/collect': 'planning.create',
        '/api/account/password': 'account.password',
        '/api/advisees': 'mentorship.index',
        '/api/mentors': 'mentorship.roster',
        '/api/research': 'research.index',
        '/api/directions': 'directions.index',
        '/api/busy': 'busy.index',
        '/api/students/<int:student_id>/research': 'research.student_profile',
        '/api/mentors/<int:mentor_id>': 'mentorship.mentor_students',
        '/api/meetings/<int:meeting_id>/schedule': 'planning.detail',
        '/api/meetings/<int:meeting_id>/affairs': 'affairs.detail',
        '/api/dashboard': 'meetings.dashboard', '/api/meetings': 'meetings.dashboard', '/api/tasks': 'meetings.dashboard', '/api/meetings/new': 'meetings.create',
        '/api/meetings/<int:meeting_id>': 'meetings.detail',
        '/api/meetings/<int:meeting_id>/report': 'reports.edit',
        '/api/reports/<int:report_id>': 'reports.detail', '/api/tasks/<int:task_id>': 'tasks.detail',
        '/api/join-settings': 'registration.manage', '/api/students': 'students.index', '/api/history': 'meetings.history', '/api/login': 'auth.login', '/api/register': 'auth.register',
    }
    for path, endpoint in aliases.items():
        app.add_url_rule(path, 'api.' + endpoint, app.view_functions[endpoint], methods=['GET'])

    app.add_url_rule('/meetings', 'ui.meeting_list', app.view_functions['meetings.dashboard'])
    app.add_url_rule('/tasks', 'ui.task_list', app.view_functions['meetings.dashboard'])

    @app.get('/api/session')
    def current_session():
        return jsonify(user=public_user(), csrf_token=csrf(), today=today(),
                       simulation=current_app.config.get('SIMULATION_INFO'))

    @app.before_request
    def vue_shell():
        if request.method != 'GET' or is_vue():
            return None
        if request.endpoint not in set(aliases.values()) | {'ui.meeting_list', 'ui.task_list'}:
            return None
        if 'text/html' not in request.headers.get('Accept', ''):
            return None
        simulation = app.config.get('SIMULATION_INFO')
        if simulation and simulation.get('login_url') and request.endpoint == 'auth.login':
            from flask import redirect
            return redirect(simulation['login_url'])
        index = Path(app.static_folder) / 'vue' / 'index.html'
        if not index.is_file():
            return '前端尚未构建，请在 frontend 目录运行 npm ci 和 npm run build。', 503
        response = send_file(index)
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.after_request
    def api_headers(response):
        if is_vue():
            if request.method == 'GET' and response.status_code in (302, 303):
                location = response.headers['Location']
                response = jsonify(error='请先登录。', login_url='/login') if g.user is None else jsonify(redirect=location)
                if g.user is None:
                    response.status_code = 401
            response.headers['Cache-Control'] = 'no-store'
        return response
