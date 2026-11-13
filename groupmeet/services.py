from flask import abort

from . import today
from .db import get_db


def get_meeting(meeting_id):
    meeting = get_db().execute(
        'SELECT m.*,u.name organizer_name FROM meetings m JOIN users u ON u.id=m.organizer_id WHERE m.id=%s',
        (meeting_id,)).fetchone()
    if meeting is None:
        abort(404, '找不到这场组会。')
    return meeting


def can_manage_meeting(user_id, meeting_id):
    """Only meeting administration; never grants approval or private-file access."""
    user = get_db().execute('SELECT * FROM users WHERE id=%s', (user_id,)).fetchone()
    meeting = get_meeting(meeting_id)
    from .mentorship import can_organize
    return bool(user and (user['role'] == 'teacher' or
                          (can_organize(user) and meeting['organizer_id'] == user_id)))


def get_material_status(meeting_id):
    get_meeting(meeting_id)
    rows = get_db().execute('''SELECT i.user_id,u.name,i.ppt_required,r.id report_id,
        r.updated_at submitted_at,
        EXISTS(SELECT 1 FROM attachments a WHERE a.report_id=r.id) has_ppt
        FROM invitations i JOIN users u ON u.id=i.user_id
        LEFT JOIN reports r ON r.meeting_id=i.meeting_id AND r.author_id=i.user_id
        WHERE i.meeting_id=%s AND i.reporter=1 ORDER BY u.id''', (meeting_id,)).fetchall()
    return [dict(row, missing=(['汇报'] if row['report_id'] is None else []) +
                 (['PPT'] if row['ppt_required'] and not row['has_ppt'] else [])) for row in rows]


def can_read_report(user, report):
    from .mentorship import can_guide
    return bool(user['role'] == 'teacher' or user['id'] == report['author_id'] or report['shared'] or can_guide(user['id'], report['author_id']))


def get_report(report_id):
    row = get_db().execute('''SELECT r.*,u.name author_name,m.title meeting_title,m.status meeting_status,
        m.start_at meeting_start FROM reports r JOIN users u ON u.id=r.author_id
        JOIN meetings m ON m.id=r.meeting_id WHERE r.id=%s''', (report_id,)).fetchone()
    if row is None:
        abort(404, '找不到这份汇报。')
    return row


def get_task(task_id, user):
    row = get_db().execute('''SELECT t.*,u.name owner_name,c.body comment_body,c.report_id,
        c.after_archive,r.meeting_id,r.title report_title,m.title meeting_title,m.start_at origin_start
        FROM tasks t JOIN users u ON u.id=t.owner_id JOIN comments c ON c.id=t.comment_id
        JOIN reports r ON r.id=c.report_id JOIN meetings m ON m.id=r.meeting_id WHERE t.id=%s''',
        (task_id,)).fetchone()
    if row is None:
        abort(404, '找不到这个事项。')
    if user['role'] != 'teacher' and row['owner_id'] != user['id']:
        abort(403, '只有事项负责人和老师可以查看处理结果。')
    return row


def overdue(task):
    return task['status'] != 'done' and task['due_date'] < today()


def required_text(name, label, limit=10000):
    from flask import request
    value = request.form.get(name, '').strip()
    if not value or len(value) > limit:
        abort(400, f'{label}不能为空，且不能超过 {limit} 字。')
    return value
