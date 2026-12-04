from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import now
from .auth import login_required
from .db import get_db, transaction
from .files import prepare_upload, store_attachment
from .services import get_meeting, get_report, get_task, meeting_has_started, required_text

from .ui import page

bp = Blueprint('tasks', __name__)


def comment_fields():
    body = required_text('body', '点评内容')
    title = request.form.get('task_title', '').strip()
    requirement = request.form.get('requirement', '').strip()
    due = request.form.get('due_date', '').strip()
    if title or requirement or due:
        title = required_text('task_title', '事项名称', 160)
        requirement = required_text('requirement', '完成要求')
        try:
            due = date.fromisoformat(due).isoformat()
        except ValueError:
            abort(400, '请填写有效的截止日期。')
    return body, title, requirement, due or None


def save_comment(db, report, teacher_id, body, title='', requirement='', due=None):
    """Called under the meeting lock by the teacher or a teacher's confirmation."""
    comment_id = db.execute('''INSERT INTO comments
        (report_id,teacher_id,body,after_archive,created_at) VALUES (%s,%s,%s,%s,%s)''',
        (report['id'], teacher_id, body, int(report['meeting_status'] == 'archived'), now())).lastrowid
    task_id = None
    if title:
        task_id = db.execute('''INSERT INTO tasks (comment_id,owner_id,title,requirement,due_date,created_at)
            VALUES (%s,%s,%s,%s,%s,%s)''', (comment_id, report['author_id'], title, requirement, due, now())).lastrowid
    from .notifications import send
    send(db, [report['author_id']], f'comment:{comment_id}', '收到教师点评', '教师已对你的汇报添加点评。', f"/reports/{report['id']}")
    if task_id:
        send(db, [report['author_id']], f'task:{task_id}:assigned', '收到跟进事项', f'{title}，截止日期：{due}。', f'/tasks/{task_id}')
    return comment_id


@bp.post('/reports/<int:report_id>/comments')
@login_required
def comment(report_id):
    if g.user['role'] != 'teacher':
        abort(403, '只有老师可以点评和布置事项。')
    fields = comment_fields()
    with transaction(('meetings', get_report(report_id)['meeting_id'])) as db:
        report = get_report(report_id)
        if not meeting_has_started(get_meeting(report['meeting_id'])):
            abort(409, '会议尚未开始，开始后即可记录点评和布置事项。')
        save_comment(db, report, g.user['id'], *fields)
    flash('点评已保存。' + ('事项已派发给汇报人。' if fields[1] else ''), 'success')
    return redirect(url_for('reports.detail', report_id=report_id))


@bp.get('/tasks/<int:task_id>')
@login_required
def detail(task_id):
    task = get_task(task_id, g.user)
    updates = get_db().execute('''SELECT x.*,u.name author_name,a.id attachment_id,a.original_name,
        r.title related_report_title,r.meeting_id related_meeting_id
        FROM task_updates x JOIN users u ON u.id=x.author_id
        LEFT JOIN attachments a ON a.update_id=x.id
        LEFT JOIN reports r ON r.id=x.related_report_id WHERE x.task_id=%s ORDER BY x.id DESC''',
        (task_id,)).fetchall()
    latest_submission = next((x for x in updates if x['kind'] == 'submit'), None)
    related = get_db().execute('''SELECT r.id,r.title,m.title meeting_title FROM reports r
        JOIN meetings m ON m.id=r.meeting_id WHERE r.author_id=%s AND m.start_at>%s
        ORDER BY m.start_at DESC''', (task['owner_id'], task['origin_start'])).fetchall()
    return page('task.html', task=task, updates=updates,
                           latest_submission=latest_submission, related=related)


@bp.post('/tasks/<int:task_id>/updates')
@login_required
def update(task_id):
    action = request.form.get('action', '')
    if action not in {'start', 'progress', 'submit'}:
        abort(400, '不支持的事项操作。')
    body = '开始处理该事项。' if action == 'start' else required_text('body', '进展或结果说明')
    prepared = prepare_upload(request.files.get('attachment'), 'result') if action == 'submit' else None
    stored_path = None
    try:
        with transaction(('tasks', task_id)) as db:
            task = get_task(task_id, g.user)
            if task['owner_id'] != g.user['id']:
                abort(403, '只有事项负责人可以提交进展和结果。')
            expected = 'pending' if action == 'start' else 'active'
            if task['status'] != expected:
                abort(409, '事项状态已改变，请刷新页面后再操作。')
            related = request.form.get('related_report_id', '') if action == 'submit' else ''
            related_id = None
            if related:
                try:
                    related_id = int(related)
                except ValueError:
                    abort(400, '请选择有效的后续汇报。')
                report = get_report(related_id)
                origin = get_report(task['report_id'])
                if report['author_id'] != task['owner_id'] or report['meeting_start'] <= origin['meeting_start']:
                    abort(400, '只能关联本人在后续组会中的汇报。')
            update_id = db.execute('''INSERT INTO task_updates
                (task_id,author_id,kind,body,related_report_id,created_at) VALUES (%s,%s,%s,%s,%s,%s)''',
                (task_id, g.user['id'], action, body, related_id, now())).lastrowid
            if prepared:
                stored_path = store_attachment(db, prepared, update_id=update_id)
            new_status = 'review' if action == 'submit' else 'active'
            db.execute('UPDATE tasks SET status=%s WHERE id=%s', (new_status, task_id))
            if action == 'submit':
                from .notifications import send, teachers
                send(db, teachers(db), f'task:{task_id}:submit:{update_id}', '事项待验收', f'{g.user["name"]}已提交事项结果。', f'/tasks/{task_id}')
    except BaseException:
        if stored_path:
            stored_path.unlink(missing_ok=True)
        raise
    flash('结果已提交，等待老师验收。' if action == 'submit' else '事项进展已更新。', 'success')
    return redirect(url_for('tasks.detail', task_id=task_id))


@bp.post('/tasks/<int:task_id>/review')
@login_required
def review(task_id):
    if g.user['role'] != 'teacher':
        abort(403, '只有老师可以验收事项。')
    decision = request.form.get('decision', '')
    if decision not in {'return', 'approve'}:
        abort(400, '请选择退回或通过。')
    body = required_text('body', '验收意见')
    try:
        submission_id = int(request.form.get('submission_id', ''))
    except ValueError:
        abort(400, '请指定本次待验收的提交。')
    with transaction(('tasks', task_id)) as db:
        task = get_task(task_id, g.user)
        latest = db.execute("SELECT id FROM task_updates WHERE task_id=%s AND kind='submit' ORDER BY id DESC LIMIT 1",
                            (task_id,)).fetchone()
        if task['status'] != 'review' or not latest or latest['id'] != submission_id:
            abort(409, '该提交已处理或不是当前待验收版本，请刷新后重试。')
        db.execute('''INSERT INTO task_updates
            (task_id,author_id,kind,body,submission_id,created_at) VALUES (%s,%s,%s,%s,%s,%s)''',
            (task_id, g.user['id'], decision, body, submission_id, now()))
        db.execute('UPDATE tasks SET status=%s WHERE id=%s',
                   ('done' if decision == 'approve' else 'active', task_id))
        from .notifications import send
        send(db, [task['owner_id']], f'task:{task_id}:{decision}:{submission_id}',
             '事项验收通过' if decision=='approve' else '事项被退回', '教师已处理你的事项提交，请查看验收意见。', f'/tasks/{task_id}')
    flash('验收通过，事项已完成。' if decision == 'approve' else '已退回，学生可以修改后再次提交。', 'success')
    return redirect(url_for('tasks.detail', task_id=task_id))
