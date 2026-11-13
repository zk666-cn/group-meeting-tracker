"""Authenticated password changes for a local research group."""
from flask import Blueprint, abort, flash, g, redirect, request, session
from werkzeug.security import check_password_hash, generate_password_hash

from . import now
from .auth import login_required
from .db import get_db, transaction
from .ui import page

bp = Blueprint('account', __name__)


@bp.route('/account/password', methods=['GET', 'POST'])
@login_required
def password():
    if request.method == 'POST':
        new = request.form.get('new_password', '')
        if not 6 <= len(new) <= 128 or not new.strip():
            abort(400, '新密码须为6—128位，不能全部为空格。')
        if new != request.form.get('confirm_password'):
            abort(400, '两次输入的新密码不一致。')
        with transaction() as db:
            user = db.execute('SELECT * FROM users WHERE id=%s FOR UPDATE', (g.user['id'],)).fetchone()
            if session.get('auth_version', 0) != user['auth_version']:
                abort(409, '密码已变更，请重新登录。')
            if not check_password_hash(user['password_hash'], request.form.get('current_password', '')):
                abort(400, '当前密码不正确。')
            if check_password_hash(user['password_hash'], new):
                abort(400, '新密码不能与当前密码相同。')
            version = user['auth_version'] + 1
            db.execute('UPDATE users SET password_hash=%s,auth_version=%s WHERE id=%s',
                       (generate_password_hash(new), version, user['id']))
        session['auth_version'] = version
        flash('密码已修改，其他已登录窗口需要重新登录。', 'success')
        return redirect('/account/password')
    return page('account_password.html')


