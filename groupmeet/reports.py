from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_from_directory, url_for

from . import now
from .auth import login_required
from .db import get_db, transaction
from .files import prepare_upload, store_attachment
from .services import can_read_report, get_meeting, get_report, get_task, meeting_has_started, required_text

from .ui import page
from . import literature

bp = Blueprint('reports', __name__)


@bp.route('/meetings/<int:meeting_id>/report', methods=['GET', 'POST'])
@login_required
def edit(meeting_id):
    if g.user['role'] != 'student':
        abort(403, '仅学生可以提交汇报；老师可查看汇报、点评和验收事项。')
    meeting = get_meeting(meeting_id)
    invitation = get_db().execute('SELECT 1 FROM invitations WHERE meeting_id=%s AND user_id=%s',
                                  (meeting_id, g.user['id'])).fetchone()
    if invitation is None:
        abort(403, '只有本场受邀成员可以提交本人汇报。')
    if meeting['status'] != 'published':
        abort(409, '本场已锁定材料，不能新增或修改汇报和 PPT。')
    report = get_db().execute('SELECT * FROM reports WHERE meeting_id=%s AND author_id=%s',
                              (meeting_id, g.user['id'])).fetchone()
    if request.method == 'POST':
        title = required_text('title', '汇报题目', 160)
        progress = required_text('progress', '本次进展')
        optional = [request.form.get(k, '').strip() for k in ('abstract', 'problems', 'next_plan')]
        if any(len(v) > 10000 for v in optional):
            abort(400, '每项内容请控制在 10000 字以内。')
        references = literature.parse(request.form['literature']) if 'literature' in request.form else None
        prepared = prepare_upload(request.files.get('ppt'), 'ppt')
        stored_path = None
        old_names = []
        try:
            with transaction(('meetings', meeting_id)) as db:
                if get_meeting(meeting_id)['status'] != 'published':
                    abort(409, '会议状态已改变，材料已锁定。')
                existing = db.execute('SELECT id FROM reports WHERE meeting_id=%s AND author_id=%s',
                                      (meeting_id, g.user['id'])).fetchone()
                stamp = now()
                values = (title, optional[0], progress, optional[1], optional[2],
                          int(request.form.get('shared') == 'yes'), stamp)
                if existing:
                    report_id = existing['id']
                    db.execute('''UPDATE reports SET title=%s,abstract=%s,progress=%s,problems=%s,
                        next_plan=%s,shared=%s,updated_at=%s WHERE id=%s''', (*values, report_id))
                else:
                    report_id = db.execute('''INSERT INTO reports
                        (title,abstract,progress,problems,next_plan,shared,updated_at,meeting_id,author_id,created_at)
                        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''', (*values, meeting_id, g.user['id'], stamp)).lastrowid
                if references is not None:
                    literature.save(db, report_id, references)
                if prepared:
                    old_names = [r['stored_name'] for r in db.execute(
                        'SELECT stored_name FROM attachments WHERE report_id=%s', (report_id,))]
                    db.execute('DELETE FROM attachments WHERE report_id=%s', (report_id,))
                    stored_path = store_attachment(db, prepared, report_id=report_id)
        except BaseException:
            if stored_path:
                stored_path.unlink(missing_ok=True)
            raise
        from pathlib import Path
        for old_name in old_names:
            try:
                (Path(current_app.config['UPLOAD_FOLDER']) / old_name).unlink(missing_ok=True)
            except OSError:
                current_app.logger.warning('Unused previous attachment could not be removed: %s', old_name)
        flash('汇报已保存。', 'success')
        return redirect(url_for('reports.detail', report_id=report_id))
    attachment = None if not report else get_db().execute('SELECT * FROM attachments WHERE report_id=%s',
                                                         (report['id'],)).fetchone()
    return page('report_form.html', meeting=meeting, report=report, attachment=attachment, literature=literature.for_report(get_db(), report['id']) if report else [])


@bp.get('/reports/<int:report_id>')
@login_required
def detail(report_id):
    report = get_report(report_id)
    if not can_read_report(g.user, report):
        abort(403, '没有权限查看这份汇报。')
    db = get_db()
    # Sharing a PPT/report does not share private teacher comments or task results.
    private = g.user['role'] == 'teacher' or g.user['id'] == report['author_id']
    comments = db.execute('''SELECT c.*,u.name teacher_name,u.academic_title teacher_title,rg.recorded_by,rec.name recorded_by_name,rg.created_at recorded_at,rg.confirmed_at FROM comments c JOIN users u ON u.id=c.teacher_id LEFT JOIN recorded_guidance rg ON rg.comment_id=c.id LEFT JOIN users rec ON rec.id=rg.recorded_by
        WHERE c.report_id=%s ORDER BY c.id''', (report_id,)).fetchall() if private else []
    tasks = db.execute('''SELECT t.* FROM tasks t JOIN comments c ON c.id=t.comment_id
        WHERE c.report_id=%s ORDER BY t.id''', (report_id,)).fetchall() if private else []
    attachment = db.execute('SELECT * FROM attachments WHERE report_id=%s', (report_id,)).fetchone()
    from .discussion import context
    return page('report.html', **context(report), report=report, comments=comments, tasks=tasks,
                           attachment=attachment, private=private,
                           can_comment=g.user['role'] == 'teacher' and meeting_has_started(get_meeting(report['meeting_id'])),
                           literature=literature.for_report(db, report_id))


@bp.get('/attachments/<int:attachment_id>/download')
@login_required
def download(attachment_id):
    row = get_db().execute('SELECT * FROM attachments WHERE id=%s', (attachment_id,)).fetchone()
    if row is None:
        abort(404, '附件不存在。')
    if row['report_id']:
        if not can_read_report(g.user, get_report(row['report_id'])):
            abort(403, '没有权限下载这份 PPT。')
    else:
        update = get_db().execute('SELECT task_id FROM task_updates WHERE id=%s',
                                  (row['update_id'],)).fetchone()
        get_task(update['task_id'], g.user)
    response = send_from_directory(current_app.config['UPLOAD_FOLDER'], row['stored_name'],
                                   as_attachment=True, download_name=row['original_name'])
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Cache-Control'] = 'private, no-store'
    return response
