"""Meeting-specific student recording duties and attributed teacher confirmation."""
import json
from flask import Blueprint, abort, flash, g, redirect, request
from . import now
from .auth import login_required
from .db import get_db, transaction
from .services import can_manage_meeting, get_meeting, get_report, meeting_has_started, required_text

bp = Blueprint('recording', __name__)
EDITABLE_RECORD_PHASES = {'during', 'awaiting_end', 'ended'}


def eligible(user):
    return user and user['role'] == 'student' and user['study_level'] in {'博士', '硕士'} and user['account_status'] == 'active'


def is_recorder(meeting, user=None):
    user = g.user if user is None else user
    return bool(eligible(user) and meeting['recorder_id'] == user['id'] and get_db().execute(
        'SELECT 1 FROM invitations WHERE meeting_id=%s AND user_id=%s', (meeting['id'], user['id'])).fetchone())


def choose_recorder(invited, organizer_id, current_id=None):
    """Validate explicit choices; omitted input preserves a valid choice or defaults to the doctoral chair."""
    rows = {r['id']: r for r in get_db().execute("SELECT id,role,study_level,account_status FROM users WHERE account_status='active'")}
    if 'recorder_id' in request.form:
        raw = request.form['recorder_id'].strip()
        if not raw:
            return None
        try:
            uid = int(raw)
        except ValueError:
            abort(400, '请选择有效的本场记录人。')
        if uid not in invited or not eligible(rows.get(uid)):
            abort(400, '记录人须为本场受邀且在组的博士或硕士。')
        return uid
    if current_id in invited and eligible(rows.get(current_id)):
        return current_id
    chair = rows.get(organizer_id)
    return organizer_id if organizer_id in invited and eligible(chair) and chair['study_level'] == '博士' else None


def context(meeting, can_manage):
    db = get_db(); recorder = is_recorder(meeting)
    open_records = meeting_has_started(meeting)
    rows = db.execute('''SELECT x.*,s.name recorder_name,t.name teacher_name,u.name student_name
        FROM recorded_guidance x JOIN users s ON s.id=x.recorded_by JOIN users t ON t.id=x.teacher_id
        JOIN reports r ON r.id=x.report_id JOIN users u ON u.id=r.author_id
        WHERE x.meeting_id=%s''' + ('' if g.user['role'] == 'teacher' else ' AND x.recorded_by=%s') +
        ' ORDER BY CASE WHEN x.status=\'pending\' THEN 0 WHEN x.status=\'returned\' THEN 1 ELSE 2 END,x.id DESC',
        (meeting['id'],) if g.user['role'] == 'teacher' else (meeting['id'], g.user['id'])).fetchall()
    for row in rows:
        row['can_edit'] = recorder and row['recorded_by'] == g.user['id'] and row['status'] in {'pending','returned'} and open_records
        row['can_review'] = g.user['role'] == 'teacher' and row['teacher_id'] == g.user['id'] and row['status'] == 'pending' and open_records
        row['history'] = json.loads(row.pop('history_json'))
    # Selecting a report by speaker does not grant its private title, body, PPT or teacher comments.
    reports = db.execute('''SELECT r.id,r.author_id,u.name author_name FROM reports r JOIN users u ON u.id=r.author_id
        WHERE r.meeting_id=%s ORDER BY u.id''', (meeting['id'],)).fetchall() if recorder else []
    teachers = db.execute("""SELECT u.id,u.name,u.academic_title FROM invitations i JOIN users u ON u.id=i.user_id
        WHERE i.meeting_id=%s AND u.role='teacher' AND u.account_status='active' ORDER BY u.id""", (meeting['id'],)).fetchall() if recorder else []
    candidates = db.execute("""SELECT u.id,u.name,u.study_level FROM invitations i JOIN users u ON u.id=i.user_id
        WHERE i.meeting_id=%s AND u.role='student' AND u.study_level IN ('博士','硕士')
        AND u.account_status='active' ORDER BY CASE WHEN u.study_level='博士' THEN 0 ELSE 1 END,u.id""", (meeting['id'],)).fetchall() if can_manage else []
    guests = db.execute('SELECT id,name,affiliation FROM meeting_guests WHERE meeting_id=%s ORDER BY id',
                        (meeting['id'],)).fetchall() if recorder else []
    expert_notes = db.execute('''SELECT f.id,f.body,f.created_at,e.name expert_name,u.name student_name
        FROM report_feedback f JOIN meeting_guests e ON e.id=f.guest_id
        JOIN reports r ON r.id=f.report_id JOIN users u ON u.id=r.author_id
        WHERE f.author_id=%s AND r.meeting_id=%s AND f.kind='expert' ORDER BY f.id DESC''',
        (g.user['id'],meeting['id'])).fetchall() if recorder else []
    can_edit_records = (can_manage or recorder) and meeting['phase'] in EDITABLE_RECORD_PHASES
    return dict(is_recorder=recorder, recorder_guests=guests, recorder_expert_notes=expert_notes,
                can_record_expert=recorder and open_records and meeting['status']!='archived', can_view_attendance=can_manage or recorder,
                can_record_attendance=can_edit_records, can_edit_notes=can_edit_records,
                can_set_recorder=can_manage and meeting['status'] not in {'archived','cancelled'}, recorder_candidates=candidates,
                recorded_guidance=rows, guidance_reports=reports, guidance_teachers=teachers,
                can_record_guidance=recorder and open_records and meeting['status'] != 'archived')


@bp.post('/meetings/<int:meeting_id>/recorder')
@login_required
def assign(meeting_id):
    from .affairs import revision, dump
    with transaction(('meetings', meeting_id)) as db:
        meeting = get_meeting(meeting_id)
        if not can_manage_meeting(g.user['id'], meeting_id):
            abort(403, '只有教师或本场负责人可以调整记录分工。')
        revision(meeting)
        if meeting['status'] in {'archived','cancelled'}:
            abort(409, '已归档或取消的会议不再调整记录人。')
        if request.form.get('expected_recorder_id', '') != str(meeting['recorder_id'] or ''):
            abort(409, '记录分工已改变，请刷新后重试。')
        if 'recorder_id' not in request.form:
            abort(400, '请选择本场记录人。')
        ids = {r['user_id'] for r in db.execute('SELECT user_id FROM invitations WHERE meeting_id=%s', (meeting_id,))}
        uid = choose_recorder(ids, meeting['organizer_id'])
        if uid != meeting['recorder_id']:
            reason = request.form.get('reason', '').strip() or '调整本场记录分工'
            if len(reason) > 2000:
                abort(400, '调整说明最多2000字。')
            db.execute('UPDATE meetings SET recorder_id=%s WHERE id=%s', (uid, meeting_id))
            aid = db.execute("INSERT INTO meeting_audit (meeting_id,kind,old_json,new_json,reason,operator_id,created_at) VALUES (%s,'recorder',%s,%s,%s,%s,%s)",
                (meeting_id, dump(dict(recorder_id=meeting['recorder_id'])), dump(dict(recorder_id=uid)), reason, g.user['id'], now())).lastrowid
            from .notifications import send
            if uid:
                send(db, [uid], f'meeting:{meeting_id}:recorder:{aid}', '你被指定为组会记录人', meeting['title']+'，请记录考勤、纪要并代录待确认意见。', f'/meetings/{meeting_id}/affairs')
    flash('本场记录分工已保存。', 'success')
    return redirect(f'/meetings/{meeting_id}/affairs')


def _version(row):
    if request.form.get('version') != str(row['version']):
        abort(409, '代录内容已更新，请刷新后核对最新版本。')


def _teacher(db, meeting_id, raw):
    try:
        uid = int(raw)
    except (ValueError, TypeError):
        abort(400, '请选择本场指导教师。')
    if not db.execute("""SELECT 1 FROM invitations i JOIN users u ON u.id=i.user_id
        WHERE i.meeting_id=%s AND u.id=%s AND u.role='teacher' AND u.account_status='active'""", (meeting_id, uid)).fetchone():
        abort(400, '指导教师须为本场受邀的在组教师。')
    return uid


def _snapshot(version, fields, teacher_id):
    body, title, requirement, due = fields
    return dict(action='submit', version=version, operator_id=g.user['id'], at=now(),
                teacher_id=teacher_id, body=body, task_title=title, requirement=requirement, due_date=due)


@bp.post('/meetings/<int:meeting_id>/guidance')
@login_required
def submit(meeting_id):
    from .tasks import comment_fields
    fields = comment_fields()
    with transaction(('meetings', meeting_id)) as db:
        meeting = get_meeting(meeting_id)
        if not is_recorder(meeting):
            abort(403, '只有本场在任记录人可以代录教师意见。')
        if not meeting_has_started(meeting):
            abort(409, '会议开始后才可代录。')
        raw_id = request.form.get('record_id', '')
        row = None
        if raw_id:
            try:
                record_id = int(raw_id)
            except ValueError:
                abort(400, '代录记录编号无效。')
            row = db.execute('SELECT * FROM recorded_guidance WHERE id=%s AND meeting_id=%s', (record_id, meeting_id)).fetchone()
            if not row:
                abort(404, '找不到这条代录记录。')
            if row['recorded_by'] != g.user['id']:
                abort(403, '只能修改本人代录的内容。')
            _version(row)
            if row['status'] == 'confirmed':
                abort(409, '已确认的代录不能改写，可新增补充记录。')
            report_id = row['report_id']
        else:
            if meeting['status'] == 'archived':
                abort(409, '归档后不再新增代录；既有待确认记录仍可处理。')
            try:
                report_id = int(request.form.get('report_id', ''))
            except ValueError:
                abort(400, '请选择本场汇报人。')
        report = get_report(report_id)
        if report['meeting_id'] != meeting_id:
            abort(400, '只能关联本场已经提交的汇报。')
        teacher_id = _teacher(db, meeting_id, request.form.get('teacher_id'))
        version = row['version'] + 1 if row else 1
        history = json.loads(row['history_json']) if row else []
        history.append(_snapshot(version, fields, teacher_id))
        body, title, requirement, due = fields
        stamp = now()
        if row:
            db.execute("""UPDATE recorded_guidance SET teacher_id=%s,body=%s,task_title=%s,requirement=%s,due_date=%s,
                status='pending',version=%s,updated_at=%s,history_json=%s WHERE id=%s""",
                (teacher_id, body, title, requirement, due, version, stamp, json.dumps(history, ensure_ascii=False), row['id']))
            record_id = row['id']
        else:
            record_id = db.execute("""INSERT INTO recorded_guidance
                (meeting_id,report_id,teacher_id,recorded_by,body,task_title,requirement,due_date,review_note,created_at,updated_at,history_json)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'',%s,%s,%s)""",
                (meeting_id, report_id, teacher_id, g.user['id'], body, title, requirement, due, stamp, stamp, json.dumps(history, ensure_ascii=False))).lastrowid
        from .notifications import send
        send(db, [teacher_id], f'guidance:{record_id}:submitted:{version}', '组会意见待你确认',
             f'{g.user["name"]}已代录意见，请核对后确认或退回。', f'/meetings/{meeting_id}/affairs')
    flash('代录已提交，教师确认前不会形成正式点评或派发事项。', 'success')
    return redirect(f'/meetings/{meeting_id}/affairs')


@bp.post('/meetings/<int:meeting_id>/guidance/<int:record_id>/review')
@login_required
def review(meeting_id, record_id):
    if g.user['role'] != 'teacher' or g.user['account_status'] != 'active':
        abort(403, '只有对应的指导教师可以确认代录意见。')
    action = request.form.get('decision')
    if action not in {'confirm','return'}:
        abort(400, '请选择确认或退回。')
    note = required_text('review_note', '退回原因', 2000) if action == 'return' else ''
    with transaction(('meetings', meeting_id)) as db:
        meeting = get_meeting(meeting_id)
        row = db.execute('SELECT * FROM recorded_guidance WHERE id=%s AND meeting_id=%s', (record_id, meeting_id)).fetchone()
        if not row:
            abort(404, '找不到这条代录记录。')
        if row['teacher_id'] != g.user['id']:
            abort(403, '请由记录中注明的指导教师本人确认。')
        _version(row)
        if row['status'] != 'pending' or not meeting_has_started(meeting):
            abort(409, '该代录当前不能确认或退回，请刷新后重试。')
        history = json.loads(row['history_json']);stamp = now()
        history.append(dict(action=action, version=row['version'], operator_id=g.user['id'], at=stamp, review_note=note))
        from .notifications import send
        if action == 'confirm':
            from .tasks import save_comment
            comment_id = save_comment(db, get_report(row['report_id']), g.user['id'], row['body'], row['task_title'], row['requirement'], row['due_date'])
            db.execute("UPDATE recorded_guidance SET status='confirmed',comment_id=%s,confirmed_at=%s,updated_at=%s,history_json=%s WHERE id=%s",
                (comment_id, stamp, stamp, json.dumps(history, ensure_ascii=False), record_id))
        else:
            db.execute("UPDATE recorded_guidance SET status='returned',review_note=%s,updated_at=%s,history_json=%s WHERE id=%s",
                (note, stamp, json.dumps(history, ensure_ascii=False), record_id))
        send(db, [row['recorded_by']], f'guidance:{record_id}:{action}:{row["version"]}',
             '代录意见已确认' if action == 'confirm' else '代录意见被退回',
             '教师已处理代录，请查看结果。', f'/meetings/{meeting_id}/affairs')
    flash('已确认，正式点评和所含事项已保存。' if action == 'confirm' else '已退回记录人修改。', 'success')
    return redirect(f'/meetings/{meeting_id}/affairs')
