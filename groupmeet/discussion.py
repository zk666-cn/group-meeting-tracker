"""Private peer suggestions and attributed expert notes, separate from teacher tasks."""
from flask import Blueprint, abort, flash, g, redirect, request, url_for

from . import now
from .auth import login_required
from .db import get_db, transaction
from .services import can_manage_meeting, can_read_report, get_report, required_text

bp = Blueprint('discussion', __name__)


def can_record_expert(report):
    return can_manage_meeting(g.user['id'], report['meeting_id']) and can_read_report(g.user, report)


def context(report):
    private = g.user['role'] == 'teacher' or g.user['id'] == report['author_id']
    args = (report['id'],) if private else (report['id'], g.user['id'])
    condition = '' if private else ' AND f.author_id=%s'
    feedback = get_db().execute('''SELECT f.*,u.name author_name,e.name expert_name,e.affiliation
        FROM report_feedback f JOIN users u ON u.id=f.author_id
        LEFT JOIN meeting_guests e ON e.id=f.guest_id WHERE f.report_id=%s''' + condition + ' ORDER BY f.id', args).fetchall()
    from .mentorship import can_guide
    is_advisor=can_guide(g.user['id'],report['author_id'])
    record = can_record_expert(report)
    guests = get_db().execute('SELECT id,name,affiliation FROM meeting_guests WHERE meeting_id=%s ORDER BY id',
                              (report['meeting_id'],)).fetchall() if record else []
    return dict(feedback=feedback, guests=guests, can_record_expert=record,is_advisor=is_advisor,
                can_suggest=g.user['role'] == 'student' and g.user['id'] != report['author_id'])


@bp.post('/reports/<int:report_id>/feedback')
@login_required
def add(report_id):
    body = required_text('body', '建议内容')
    kind = request.form.get('kind')
    with transaction(('meetings', get_report(report_id)['meeting_id'])) as db:
        report = get_report(report_id)
        if not can_read_report(g.user, report):
            abort(403, '不能访问未共享的汇报，也不能向该汇报提交建议。')
        guest_id = None
        if kind == 'peer':
            if g.user['role'] != 'student' or g.user['id'] == report['author_id']:
                abort(403, '交流建议由其他组内学生提出。')
        elif kind == 'expert':
            if not can_record_expert(report):
                abort(403, '专家意见仅由导师或本场组织者代录。')
            try:
                guest_id = int(request.form.get('guest_id', ''))
            except ValueError:
                abort(400, '请选择本场校外专家。')
            if not db.execute('SELECT id FROM meeting_guests WHERE id=%s AND meeting_id=%s',
                              (guest_id, report['meeting_id'])).fetchone():
                abort(400, '该专家不属于本场组会。')
        else:
            abort(400, '不支持的建议类型。')
        # Task creation deliberately remains in the teacher-comment endpoint.
        db.execute('INSERT INTO report_feedback (report_id,author_id,kind,guest_id,body,created_at) VALUES (%s,%s,%s,%s,%s,%s)',
                   (report_id, g.user['id'], kind, guest_id, body, now()))
    flash('交流建议已保存。' if kind == 'peer' else '专家意见已代录，来源与记录人已保留。', 'success')
    return redirect(url_for('reports.detail', report_id=report_id))
