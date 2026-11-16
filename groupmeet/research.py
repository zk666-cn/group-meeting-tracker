"""Student-maintained research records; faculty can read, students edit only their own."""
from datetime import date

from flask import Blueprint, abort, flash, g, redirect, request

from . import now, today
from .auth import login_required
from .db import get_db, transaction
from .ui import page

bp = Blueprint('research', __name__)
STATUSES = {'paper': {'published', 'submitted', 'writing'}, 'patent': {'drafting', 'applied', 'granted'}}


def summary(rows):
    counts = dict(published=0, submitted=0, writing=0, patent=0)
    for row in rows:
        counts[row['status'] if row['kind'] == 'paper' else 'patent'] += 1
    return counts


def profile(student_id):
    student = get_db().execute("SELECT id,name,student_no,username,entry_year,study_level,college,degree_type,major,major_field,account_status FROM users WHERE id=%s AND role='student'", (student_id,)).fetchone()
    if not student:
        abort(404, '找不到该学生。')
    if g.user['role'] != 'teacher' and g.user['id'] != student_id:
        abort(403, '只能查看自己的科研成果；导师可查看组内学生。')
    rows = get_db().execute('SELECT * FROM student_research WHERE student_id=%s ORDER BY updated_at DESC,id DESC', (student_id,)).fetchall()
    return page('research.html', student=student, records=rows, summary=summary(rows),
                can_edit=g.user['role'] == 'student' and g.user['id'] == student_id)


@bp.get('/research')
@login_required
def index():
    if g.user['role'] != 'student':
        return redirect('/students')
    return profile(g.user['id'])


@bp.get('/students/<int:student_id>/research')
@login_required
def student_profile(student_id):
    return profile(student_id)


def values():
    kind, status = request.form.get('kind'), request.form.get('status')
    if kind not in STATUSES or status not in STATUSES[kind]:
        abort(400, '请选择有效的成果类别和状态。')
    result = dict(kind=kind, status=status)
    for field, label, limit in [('title','题目',200), ('venue','刊物或申请单位',200), ('reference_no','编号',120), ('notes','备注',3000)]:
        text = request.form.get(field, '').strip()
        if (field == 'title' and not text) or len(text) > limit or '\x00' in text:
            abort(400, f'{label}须有效填写，最多{limit}字。')
        result[field] = text
    supplied = request.form.get('record_date', '').strip()
    try:
        result['record_date'] = date.fromisoformat(supplied).isoformat() if supplied else None
        if supplied and (result['record_date'] > today() or len(supplied) != 10):
            raise ValueError
    except ValueError:
        abort(400, '日期须为有效日期且不能晚于今天；未确定可留空。')
    return result


@bp.post('/research')
@bp.post('/research/<int:record_id>')
@login_required
def save(record_id=None):
    if g.user['role'] != 'student':
        abort(403, '科研成果由学生本人填写，导师只读。')
    with transaction() as db:
        old = db.execute('SELECT * FROM student_research WHERE id=%s FOR UPDATE', (record_id,)).fetchone() if record_id else None
        if record_id and not old:
            abort(404, '成果记录不存在。')
        if old and old['student_id'] != g.user['id']:
            abort(403, '只能修改自己的成果。')
        action = request.form.get('action', 'save')
        if action == 'delete' and old:
            db.execute('DELETE FROM student_research WHERE id=%s', (record_id,))
        elif action == 'save':
            row = values()
            fields = ('kind','status','title','venue','reference_no','record_date','notes')
            data = tuple(row[k] for k in fields)
            if old:
                db.execute('UPDATE student_research SET kind=%s,status=%s,title=%s,venue=%s,reference_no=%s,record_date=%s,notes=%s,updated_at=%s WHERE id=%s', (*data,now(),record_id))
            else:
                db.execute('INSERT INTO student_research (kind,status,title,venue,reference_no,record_date,notes,student_id,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)', (*data,g.user['id'],now(),now()))
        else:
            abort(400, '无效操作。')
    flash('成果记录已删除。' if action == 'delete' else '成果记录已保存。', 'success')
    return redirect('/research')
