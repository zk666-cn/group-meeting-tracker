"""Remove a selected meeting and its dependent records from a simulation."""

import hashlib
import json
from pathlib import Path

from flask import abort, current_app, g

from .db import get_db
from .mentorship import can_organize
from .services import get_meeting


def deletable_meetings(db, user, meeting_id=None):
    if not current_app.config.get('SIMULATION_INFO') or not can_organize(user):
        return set()
    where = '' if meeting_id is None else ' WHERE m.id=%s'
    params = () if meeting_id is None else (meeting_id,)
    if user['role'] == 'teacher' and user['mentor_type'] == 'primary':
        return {row['id'] for row in db.execute('SELECT m.id FROM meetings m' + where, params)}

    # Legacy manual scheduling keeps the publishing actor in its audit record.
    # Otherwise use the original organizer for older meetings without a publisher.
    where += ' WHERE ' if not where else ' AND '
    rows = db.execute(f'''SELECT m.id FROM meetings m{where}COALESCE(
        m.publisher_id,
        (SELECT a.operator_id FROM meeting_audit a WHERE a.meeting_id=m.id
         AND a.kind='manual_publish' ORDER BY a.id DESC LIMIT 1),
        (SELECT CAST(JSON_UNQUOTE(JSON_EXTRACT(a.old_json,'$.organizer_id')) AS UNSIGNED)
         FROM meeting_audit a WHERE a.meeting_id=m.id AND a.kind='handover' AND JSON_VALID(a.old_json)
         ORDER BY a.id LIMIT 1),
        m.organizer_id)=%s''', (*params, user['id']))
    return {row['id'] for row in rows}


def cleanup_meeting(meeting_id):
    if not current_app.config.get('SIMULATION_INFO'):
        abort(403, '只有模拟环境可以删除组会记录。')
    meeting = get_meeting(meeting_id)
    if meeting_id not in deletable_meetings(get_db(), g.user, meeting_id):
        abort(403, '只有大导师或本场发布人可以删除组会。')
    return meeting


def _related_values(db, table, field, values, column='id'):
    if not values:
        return []
    slots = ','.join(['%s'] * len(values))
    return [row[0] for row in db.execute(
        f'SELECT {column} FROM {table} WHERE {field} IN ({slots}) ORDER BY {column}', values)]


def _delete_rows(db, table, field, values):
    if values:
        slots = ','.join(['%s'] * len(values))
        db.execute(f'DELETE FROM {table} WHERE {field} IN ({slots})', values)


def _selection(db, meeting):
    mid = meeting['id']
    reports = _related_values(db, 'reports', 'meeting_id', [mid])
    comments = _related_values(db, 'comments', 'report_id', reports)
    tasks = _related_values(db, 'tasks', 'comment_id', comments)
    updates = _related_values(db, 'task_updates', 'task_id', tasks)
    files = sorted(set(
        _related_values(db, 'attachments', 'report_id', reports, 'stored_name')
        + _related_values(db, 'attachments', 'update_id', updates, 'stored_name')
        + _related_values(db, 'meeting_assets', 'meeting_id', [mid], 'stored_name')
    ))
    linked = bool(db.execute('''SELECT 1 FROM task_updates x
        JOIN reports linked_report ON linked_report.id=x.related_report_id
        JOIN tasks t ON t.id=x.task_id JOIN comments c ON c.id=t.comment_id
        JOIN reports source_report ON source_report.id=c.report_id
        WHERE linked_report.meeting_id=%s AND source_report.meeting_id<>%s LIMIT 1''',
        (mid, mid)).fetchone())
    token = hashlib.sha256(json.dumps([
        mid, meeting['title'], meeting['created_at'], meeting['status'], reports, comments,
        tasks, updates, files, linked,
    ], ensure_ascii=False).encode()).hexdigest()
    return reports, comments, tasks, updates, files, linked, token


def cleanup_preview(db, meeting):
    reports, _, tasks, _, files, linked, token = _selection(db, meeting)
    return dict(reports=len(reports), tasks=len(tasks), files=len(files),
                blocked=linked, token=token)


def delete_meeting_records(db, meeting, confirmation):
    mid = meeting['id']
    # Keep task submissions and cross-meeting report links stable through deletion.
    db.execute('SELECT id FROM reports WHERE meeting_id=%s FOR UPDATE', (mid,))
    db.execute('''SELECT t.id FROM tasks t JOIN comments c ON c.id=t.comment_id
        JOIN reports r ON r.id=c.report_id WHERE r.meeting_id=%s FOR UPDATE''', (mid,))
    reports, comments, tasks, updates, files, linked, token = _selection(db, meeting)
    if linked:
        abort(409, '其他组会的跟进事项引用了本场汇报，当前不能删除。')
    if confirmation != token:
        abort(409, '这场组会的记录已变化，请关闭弹窗，重新核对后删除。')

    path = f'/meetings/{mid}'
    db.execute('DELETE FROM notifications WHERE target_url=%s OR target_url LIKE %s', (path, path + '/%'))
    _delete_rows(db, 'notifications', 'target_url',
                 [f'/reports/{rid}' for rid in reports] + [f'/tasks/{tid}' for tid in tasks])

    for field, ids in (('report_id', reports), ('update_id', updates)):
        _delete_rows(db, 'attachments', field, ids)
    if updates:
        # Review rows reference earlier submissions within the same deleted task.
        slots = ','.join(['%s'] * len(updates))
        db.execute(f'UPDATE task_updates SET submission_id=NULL WHERE id IN ({slots})', updates)
        _delete_rows(db, 'task_updates', 'id', updates)
    _delete_rows(db, 'tasks', 'id', tasks)
    _delete_rows(db, 'recorded_guidance', 'meeting_id', [mid])
    _delete_rows(db, 'comments', 'id', comments)
    for table in ('report_feedback', 'report_literature'):
        _delete_rows(db, table, 'report_id', reports)
    _delete_rows(db, 'reports', 'id', reports)
    rounds = _related_values(db, 'availability_rounds', 'meeting_id', [mid])
    _delete_rows(db, 'availability_answers', 'round_id', rounds)
    for table in ('availability_rounds', 'invitations', 'meeting_guests', 'meeting_agendas',
                  'meeting_audit', 'leaves', 'attendance', 'attendance_corrections',
                  'archive_records', 'meeting_notes', 'meeting_assets'):
        _delete_rows(db, table, 'meeting_id', [mid])
    _delete_rows(db, 'meetings', 'id', [mid])
    return files


def remove_meeting_files(stored_names):
    folder = Path(current_app.config['UPLOAD_FOLDER'])
    for name in stored_names:
        if Path(name).name != name or name in {'', '.', '..'}:
            current_app.logger.warning('Skipped an invalid simulation attachment name during meeting deletion.')
            continue
        try:
            (folder / name).unlink(missing_ok=True)
        except OSError:
            current_app.logger.exception('Could not clean up a deleted simulation meeting attachment.')
