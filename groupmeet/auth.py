from functools import wraps
import re

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from .db import get_db, pymysql, transaction

from .ui import page

bp = Blueprint('auth', __name__)


@bp.route('/register', methods=['GET', 'POST'])
def register():
    if g.user is not None:
        return redirect(url_for('meetings.dashboard'))
    from .registration import settings, verify_code, needs_setup, registration_context
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        name = request.form.get('name', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')
        title = request.form.get('academic_title','').strip()
        error = None
        if not re.fullmatch(r'[A-Za-z0-9_]{3,32}', username):
            error = '账号须为3—32位英文字母、数字或下划线，区分大小写。'
        elif not name or len(name) > 80 or not name.isprintable():
            error = '请填写姓名，最多80字，不包含换行或控制字符。'
        elif not 8 <= len(password) <= 128 or not password.strip():
            error = '密码须为8—128位，不能全部为空格。'
        elif password != confirm:
            error = '两次输入的密码不一致。'
        elif title and title not in {'教授','副教授','讲师'}:
            error = '职称请选择教授、副教授或讲师。'
        if error:
            return page('register.html', error=error, **registration_context()), 400
        # The role is fixed server-side; submitted identity/permission fields are ignored.
        password_hash = generate_password_hash(password)
        try:
            with transaction() as db:
                row = settings(lock=True)
                initial = needs_setup()
                if initial:
                    group_name = request.form.get('group_name', '').strip()
                    if not group_name or len(group_name) > 80 or not group_name.isprintable():
                        from flask import abort
                        abort(400, '首次使用请填写课题组名称，最多80字。')
                    db.execute('UPDATE registration_settings SET group_name=%s WHERE id=1', (group_name,))
                else:
                    if request.form.get('setup') == 'yes':
                        from flask import abort
                        abort(409, '本系统已完成初始化，请登录或使用导师加入码注册。')
                    verify_code(row, request.form.get('join_code', ''))
                db.execute('''INSERT INTO users (username,name,password_hash,role,is_organizer,mentor_type,academic_title,college)
                    VALUES (%s,%s,%s,'teacher',0,%s,%s,'计算机科学与技术学院')''', (username, name, password_hash, 'primary' if initial else 'assistant',title or None))
        except pymysql.IntegrityError as error:
            if error.args[0] != 1062:
                raise
            return page('register.html', error='该账号已被使用，请换一个账号。', **registration_context()), 409
        session.clear()
        flash('注册成功，请使用新账号登录。', 'success')
        return redirect(url_for('auth.login'))
    return page('register.html', **registration_context())


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return redirect(url_for('auth.login'))
        return view(*args, **kwargs)
    return wrapped


@bp.route('/login', methods=['GET', 'POST'])
def login():
    if g.user is not None and request.method == 'GET':
        return redirect(url_for('meetings.dashboard'))
    if request.method == 'POST':
        user = get_db().execute('SELECT * FROM users WHERE username=%s',
                                (request.form.get('username', '').strip(),)).fetchone()
        if user and (user['account_status']=='active' or user['role']=='student' and user['account_status']=='suspended') and check_password_hash(user['password_hash'], request.form.get('password', '')):
            from .simulation_identity import matches_window, mismatch_message
            if not matches_window(user):
                flash(mismatch_message(), 'error')
                return page('login.html', error=mismatch_message()), 403
            session.clear()
            session['user_id'] = user['id']
            session['auth_version'] = user['auth_version']
            session.permanent = request.form.get('remember') == 'yes'
            return redirect(url_for('meetings.dashboard'))
        flash('账号或密码不正确，请重新输入。', 'error')
    return page('login.html')


@bp.post('/logout')
@login_required
def logout():
    session.clear()
    return redirect(url_for('auth.login'))
