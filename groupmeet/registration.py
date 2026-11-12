"""One research group: existing teachers invite new teachers."""
import hmac
import secrets

from flask import Blueprint, abort, flash, g, request, url_for, redirect

from . import now
from .auth import login_required
from .db import get_db, transaction
from .ui import page

bp = Blueprint('registration', __name__)


def settings(lock=False):
    db = get_db()
    # Lock exclusively from the first statement; INSERT IGNORE would take a
    # shared duplicate-key lock and deadlock when concurrent signups upgrade it.
    if lock:
        db.execute('INSERT INTO registration_settings (id,enabled) VALUES (1,0) ON DUPLICATE KEY UPDATE id=id')
    elif db.execute('SELECT id FROM registration_settings WHERE id=1').fetchone() is None:
        db.execute('INSERT INTO registration_settings (id,enabled) VALUES (1,0) ON DUPLICATE KEY UPDATE id=id')
    return db.execute('SELECT * FROM registration_settings WHERE id=1' + (' FOR UPDATE' if lock else '')).fetchone()


def needs_setup():
    # Only a genuinely empty installation can be claimed. Never infer this
    # from teacher count or from a temporarily closed invitation switch.
    return get_db().execute('SELECT 1 FROM users LIMIT 1').fetchone() is None


def registration_context():
    row = settings()
    initial = needs_setup()
    return dict(needs_setup=initial, registration_open=initial or bool(row['enabled']))


def verify_code(row, supplied):
    code = supplied.strip().upper()
    if not row['enabled'] or not row['invite_code']:
        abort(403, '导师注册暂未开放，请联系本课题组已有导师。')
    if len(code) > 64 or not hmac.compare_digest(code.encode('utf-8'), row['invite_code'].encode('ascii')):
        abort(403, '导师加入码无效，请联系本课题组已有导师。')


@bp.route('/join-settings', methods=['GET', 'POST'])
@login_required
def manage():
    if g.user['role'] != 'teacher':
        abort(403, '只有导师可以管理导师加入码。')
    if request.method == 'POST':
        with transaction() as db:
            row = settings(lock=True)
            action = request.form.get('action')
            if action == 'rotate':
                code, enabled = secrets.token_hex(10).upper(), 1
            elif action in {'pause', 'resume'}:
                code, enabled = row['invite_code'], int(action == 'resume')
                if enabled and not code:
                    abort(400, '请先生成课题组加入码。')
            else:
                abort(400, '不支持的注册设置操作。')
            db.execute('UPDATE registration_settings SET invite_code=%s,enabled=%s,updated_by=%s,updated_at=%s WHERE id=1',
                       (code, enabled, g.user['id'], now()))
        flash('加入码已更新，原加入码立即失效。' if action == 'rotate' else ('已暂停成员注册。' if action == 'pause' else '已开放成员注册。'), 'success')
        return redirect(url_for('registration.manage'))
    return page('teacher_invitation.html', settings=dict(settings()))
