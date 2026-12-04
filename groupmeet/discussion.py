"""Private peer suggestions and attributed expert notes, separate from teacher tasks."""
from flask import Blueprint, abort, flash, g, redirect, request, url_for

from . import now
from .auth import login_required
from .db import get_db, transaction
from .services import can_manage_meeting, can_read_report, get_report, required_text

bp = Blueprint('discussion', __name__)


def can_record_expert(report):
    from .recording import is_recorder
    from .services import get_meeting, meeting_has_started
    meeting = get_meeting(report['meeting_id'])
    if is_recorder(meeting) and meeting_has_started(meeting) and meeting['status']!='archived':
        return True
    if meeting['status']=='cancelled':
        return False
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
                can_suggest=report['meeting_status']!='cancelled' and g.user['role'] == 'student' and g.user['id'] != report['author_id'])


@bp.post('/reports/<int:report_id>/feedback')
@login_required
def add(report_id):
    body = required_text('body', '建议内容')
    kind = request.form.get('kind')
    with transaction(('meetings', get_report(report_id)['meeting_id'])) as db:
        report = get_report(report_id)
        if report['meeting_status']=='cancelled':
            abort(409,'会议已取消，现有交流记录仅供查阅。')
        if kind != 'expert' and not can_read_report(g.user, report):
            abort(403, '不能访问未共享的汇报，也不能向该汇报提交建议。')
        guest_id = None
        if kind == 'peer':
            if g.user['role'] != 'student' or g.user['id'] == report['author_id']:
                abort(403, '交流建议由其他组内学生提出。')
        elif kind == 'expert':
            if not can_record_expert(report):
                abort(403, '只有有权办理的教师、负责人或本场记录人可以代录专家意见。')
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
    if not can_read_report(g.user, report):
        return redirect(f'/meetings/{report["meeting_id"]}/affairs')
    if request.form.get('from_affairs') == 'yes':
        return redirect(f'/meetings/{report["meeting_id"]}/affairs')
    return redirect(url_for('reports.detail', report_id=report_id))
