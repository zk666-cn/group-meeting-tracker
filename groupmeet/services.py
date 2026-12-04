from flask import abort

from . import today, now
from .db import get_db


def get_meeting(meeting_id):
    meeting = get_db().execute(
        'SELECT m.*,u.name organizer_name,d.name direction_name,rec.name recorder_name FROM meetings m JOIN users u ON u.id=m.organizer_id LEFT JOIN research_directions d ON d.id=m.direction_id LEFT JOIN users rec ON rec.id=m.recorder_id WHERE m.id=%s',
        (meeting_id,)).fetchone()
    if meeting is None:
        abort(404, '找不到这场组会。')
    meeting['phase'] = meeting_phase(meeting)
    from .directions import grouped
    return grouped(meeting)


def meeting_phase(meeting):
    if meeting['status'] != 'published':
        return meeting['status']
    stamp = now()
    if stamp < meeting['start_at']:
        return 'before'
    return 'during' if stamp < meeting['end_at'] else 'awaiting_end'


def meeting_has_started(meeting):
    """Meeting records open at the start; each action keeps its own archive lock."""
    return meeting_phase(meeting) in {'during', 'awaiting_end', 'ended', 'archived'}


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


def validate_meeting_times(start, end):
    if start.date() != end.date():
        abort(400, '组会须在同一天内举行，多天活动请分场登记。')
    if (end-start).total_seconds() > 8*60*60:
        abort(400, '单场组会最长8小时，请检查结束时间。')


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
        c.after_archive,r.meeting_id,r.title report_title,m.title meeting_title,m.start_at origin_start,teacher.name teacher_name,rec.name recorded_by_name,rg.created_at recorded_at,rg.confirmed_at
        FROM tasks t JOIN users u ON u.id=t.owner_id JOIN comments c ON c.id=t.comment_id
        JOIN reports r ON r.id=c.report_id JOIN meetings m ON m.id=r.meeting_id
        JOIN users teacher ON teacher.id=c.teacher_id LEFT JOIN recorded_guidance rg ON rg.comment_id=c.id
        LEFT JOIN users rec ON rec.id=rg.recorded_by WHERE t.id=%s''',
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
