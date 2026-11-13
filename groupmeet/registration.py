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
    mentors = get_db().execute("SELECT id,name,username,mentor_type,academic_title FROM users WHERE role='teacher' AND account_status='active' ORDER BY id").fetchall()
    return page('teacher_invitation.html', settings=dict(settings()), mentors=mentors,
                can_assign_mentors=g.user['mentor_type']=='primary')


@bp.post('/mentors/<int:mentor_id>/type')
@login_required
def set_mentor_type(mentor_id):
    target_type = request.form.get('mentor_type')
    if g.user['role'] != 'teacher' or g.user['mentor_type'] != 'primary':
        abort(403, '只有大导师可以设置导师身份。')
    if target_type not in {'primary','assistant'}:
        abort(400, '请选择大导师或小导师。')
    with transaction() as db:
        settings(lock=True)
        actor = db.execute('SELECT role,mentor_type FROM users WHERE id=%s', (g.user['id'],)).fetchone()
        if actor['role'] != 'teacher' or actor['mentor_type'] != 'primary':
            abort(403, '导师身份已调整，请刷新页面。')
        target = db.execute("SELECT * FROM users WHERE id=%s AND role='teacher' AND account_status='active' FOR UPDATE", (mentor_id,)).fetchone()
        if not target:
            abort(404, '找不到在组导师。')
        if target['mentor_type']=='primary' and target_type=='assistant':
            count = db.execute("SELECT COUNT(*) FROM users WHERE role='teacher' AND mentor_type='primary' AND account_status='active'").fetchone()[0]
            if count <= 1:
                abort(409, '课题组至少保留一位大导师。')
        db.execute('UPDATE users SET mentor_type=%s WHERE id=%s', (target_type,mentor_id))
        if target_type=='primary':
            db.execute('DELETE FROM student_mentors WHERE mentor_id=%s',(mentor_id,))
    flash('导师身份已更新。', 'success')
    return redirect(url_for('registration.manage'))


@bp.post('/mentors/<int:mentor_id>/profile')
@login_required
def mentor_profile(mentor_id):
    from .mentorship import TITLES
    title=request.form.get('academic_title','')
    if g.user['role']!='teacher' or (g.user['mentor_type']!='primary' and g.user['id']!=mentor_id):
        abort(403,'只能修改本人职称，或由大导师修改。')
    if title not in TITLES:
        abort(400,'职称请选择教授、副教授或讲师。')
    with transaction() as db:
        settings(lock=True)
        actor=db.execute('SELECT role,mentor_type FROM users WHERE id=%s',(g.user['id'],)).fetchone()
        if actor['role']!='teacher' or (actor['mentor_type']!='primary' and g.user['id']!=mentor_id):
            abort(403,'导师身份已调整，请刷新页面。')
        if not db.execute("SELECT id FROM users WHERE id=%s AND role='teacher' AND account_status='active' FOR UPDATE",(mentor_id,)).fetchone():
            abort(404,'找不到在组导师。')
        db.execute('UPDATE users SET academic_title=%s WHERE id=%s',(title,mentor_id))
    flash('导师职称已更新。','success')
    return redirect(url_for('registration.manage'))
