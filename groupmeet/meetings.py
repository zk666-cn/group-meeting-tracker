from datetime import datetime

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import now
from .auth import login_required
from .db import get_db, transaction
from .meeting_cleanup import cleanup_meeting, cleanup_preview, deletable_meetings, delete_meeting_records, remove_meeting_files
from .services import can_manage_meeting, get_material_status, get_meeting, required_text

from .ui import page
from .meeting_rules import schedule_transaction,check_conflicts,warn_conflicts,meeting_conflicts

bp = Blueprint('meetings', __name__)


@bp.get('/')
@login_required
def dashboard():
    db = get_db()
    meetings = db.execute('''SELECT m.*,u.name organizer_name,d.name direction_name,
        EXISTS(SELECT 1 FROM invitations i WHERE i.meeting_id=m.id AND i.user_id=%s) is_invited,
        EXISTS(SELECT 1 FROM invitations i WHERE i.meeting_id=m.id AND i.user_id=%s AND i.required=1) is_required,
        EXISTS(SELECT 1 FROM invitations i WHERE i.meeting_id=m.id AND i.user_id=%s AND i.reporter=1) is_reporter,
        (SELECT COUNT(*) FROM invitations i WHERE i.meeting_id=m.id) invited_count
        FROM meetings m JOIN users u ON u.id=m.organizer_id LEFT JOIN research_directions d ON d.id=m.direction_id
        ORDER BY CASE WHEN m.status='published' THEN 0 ELSE 1 END,m.start_at DESC''', (g.user['id'],)*3).fetchall()
    condition = '' if g.user['role'] == 'teacher' else 'WHERE t.owner_id=%s'
    args = () if g.user['role'] == 'teacher' else (g.user['id'],)
    tasks = db.execute(f'''SELECT t.*,u.name owner_name,m.title meeting_title,m.direction_id,m.meeting_type,m.direction_ids_json
        FROM tasks t JOIN users u ON u.id=t.owner_id JOIN comments c ON c.id=t.comment_id
        JOIN reports r ON r.id=c.report_id JOIN meetings m ON m.id=r.meeting_id
        {condition} ORDER BY CASE WHEN t.status='done' THEN 1 ELSE 0 END,t.due_date,t.id''', args).fetchall()
    from .directions import choices,grouped
    meetings=[grouped(m) for m in meetings]
    tasks=[grouped(t) for t in tasks]
    from .overview import teacher_summary
    from .weekly import context as weekly_context
    from .mentorship import can_organize
    weekly_templates = weekly_context() if can_organize(g.user) else []
    deletable = sorted(deletable_meetings(db, g.user)) if request.path == '/api/meetings' else []
    return page('dashboard.html', meetings=meetings, tasks=tasks,directions=choices(), weekly_templates=weekly_templates, deletable_meetings=deletable, summary=teacher_summary() if g.user['role']=='teacher' else None)


@bp.route('/meetings/new', methods=['GET', 'POST'])
@login_required
def create():
    from .mentorship import can_organize
    if not can_organize(g.user):
        abort(403, '只有教师、在组博士和获授权的在组硕士可以发布组会。')
    users = get_db().execute("SELECT id,name,role,study_level,direction_id,mentor_type,academic_title FROM users WHERE account_status='active' ORDER BY role,id").fetchall()
    from .mentorship import with_roles
    users=with_roles(users)
    if request.method == 'POST':
        title = required_text('title', '组会名称', 120)
        location = required_text('location', '地点', 120)
        try:
            start = datetime.fromisoformat(request.form.get('start_at', ''))
            end = datetime.fromisoformat(request.form.get('end_at', ''))
            if start.tzinfo or end.tzinfo or start >= end:
                raise ValueError
            invited = {int(v) for v in request.form.getlist('invited')}
            required = {int(v) for v in request.form.getlist('required')}
            reporters = {int(v) for v in request.form.getlist('reporter')}
            ppt = {int(v) for v in request.form.getlist('ppt_required')}
        except ValueError:
            abort(400, '请填写有效的人员和起止时间，结束时间应晚于开始时间。')
        from .services import validate_meeting_times
        validate_meeting_times(start, end)
        if not invited or not invited <= {u['id'] for u in users}:
            abort(400, '请至少选择一名有效的受邀人。')
        if not (required <= invited and reporters <= invited and ppt <= reporters):
            abort(400, '人员选择不一致，请检查参会成员及汇报要求。')
        if not reporters <= {u['id'] for u in users if u['role'] == 'student'}:
            abort(400, '预计汇报人只能选择学生，老师无需提交学生汇报。')
        if request.form.get('confirmed') != 'yes':
            abort(400, '请先确认已与老师及必到人员协调好会议时间。')
        guest_names = request.form.getlist('guest_name')
        guest_affiliations = request.form.getlist('guest_affiliation')
        if len(guest_names) != len(guest_affiliations) or len(guest_names) > 10:
            abort(400, '校外专家最多10位，请完整填写姓名与单位信息。')
        guests = []
        for name, affiliation in zip(guest_names, guest_affiliations):
            name, affiliation = name.strip(), affiliation.strip()
            if not name and not affiliation:
                continue
            if not name or len(name) > 80 or len(affiliation) > 120 or not name.isprintable() or (affiliation and not affiliation.isprintable()):
                abort(400, '请填写有效专家姓名，姓名最多80字、单位最多120字。')
            guests.append((name, affiliation))
        from .directions import audience
        with schedule_transaction() as db:
            if not can_organize(db.execute('SELECT * FROM users WHERE id=%s',(g.user['id'],)).fetchone()):
                abort(403,'当前账号已无组织权限。')
            if not invited<={u['id'] for u in db.execute("SELECT id FROM users WHERE account_status='active'")}:abort(409,'成员状态已变化，请刷新名单。')
            grouping=audience(invited,required)
            from .recording import choose_recorder
            recorder_id=choose_recorder(invited,g.user['id'])
            if request.form.get('weekly') == 'yes':
                from .weekly import save
                save(db,title,location,start,end,grouping,invited,required,reporters,ppt,recorder_id,guests)
                flash('固定周会已保存，系统将在到期时检查并发布。','success')
                return redirect('/meetings')
            warnings=check_conflicts(invited,required,start.isoformat(timespec='seconds'),end.isoformat(timespec='seconds'))
            meeting_id = db.execute('''INSERT INTO meetings
                (title,location,organizer_id,publisher_id,status,start_at,end_at,created_at,direction_id,meeting_type,direction_ids_json)
                VALUES (%s,%s,%s,%s,'published',%s,%s,%s,%s,%s,%s)''',
                (title, location, g.user['id'], g.user['id'], start.isoformat(timespec='seconds'),
                 end.isoformat(timespec='seconds'), now(),grouping['direction_id'],grouping['meeting_type'],grouping['direction_ids_json'])).lastrowid
            db.executemany('''INSERT INTO invitations
                (meeting_id,user_id,required,reporter,ppt_required) VALUES (%s,%s,%s,%s,%s)''',
                [(meeting_id, uid, int(uid in required), int(uid in reporters), int(uid in ppt))
                 for uid in sorted(invited)])
            db.execute('UPDATE meetings SET recorder_id=%s WHERE id=%s', (recorder_id, meeting_id))
            if guests:
                db.executemany('INSERT INTO meeting_guests (meeting_id,name,affiliation) VALUES (%s,%s,%s)',
                               [(meeting_id, name, affiliation) for name, affiliation in guests])
            from .notifications import meeting_event
            from .agenda import publish as publish_agenda
            publish_agenda(db,meeting_id)
            meeting_event(db, meeting_id, 'published', '组会已发布', f'{title}，{start:%Y-%m-%d %H:%M}，{location}。')
        warn_conflicts(warnings)
        flash('组会已发布，名单与材料要求已固定。', 'success')
        return redirect(url_for('meetings.detail', meeting_id=meeting_id))
    from .directions import meeting_context
    return page('meeting_form.html', users=users,**meeting_context())


@bp.get('/meetings/<int:meeting_id>')
@login_required
def detail(meeting_id):
    meeting = get_meeting(meeting_id)
    db = get_db()
    people = db.execute('''SELECT i.*,u.name,u.role,u.study_level,u.account_status,u.mentor_type,u.academic_title FROM invitations i JOIN users u ON u.id=i.user_id
        WHERE i.meeting_id=%s ORDER BY i.reporter DESC,u.id''', (meeting_id,)).fetchall()
    from .mentorship import with_roles
    people=with_roles(people)
    reports = db.execute('''SELECT r.*,u.name author_name FROM reports r JOIN users u ON u.id=r.author_id
        WHERE r.meeting_id=%s ORDER BY r.id''', (meeting_id,)).fetchall()
    own = next((r for r in reports if r['author_id'] == g.user['id']), None)
    materials = get_material_status(meeting_id)
    if not can_manage_meeting(g.user['id'], meeting_id):
        from .services import can_read_report
        materials = [m for m in materials if m['user_id'] == g.user['id']]
        reports = [r for r in reports if can_read_report(g.user, r)]
    from .agenda import context as agenda_context
    agenda=agenda_context(meeting,can_manage_meeting(g.user['id'],meeting_id),people)
    return page('meeting.html',agenda=agenda, meeting_conflicts=meeting_conflicts(meeting),meeting=meeting, people=people, reports=reports,
                           own=own, materials=materials,
                           guests=db.execute('SELECT id,name,affiliation FROM meeting_guests WHERE meeting_id=%s ORDER BY id', (meeting_id,)).fetchall())


@bp.post('/meetings/<int:meeting_id>/end')
@login_required
def end(meeting_id):
    with transaction(('meetings', meeting_id)) as db:
        meeting = get_meeting(meeting_id)
        if not can_manage_meeting(g.user['id'], meeting_id):
            abort(403, '只能结束自己负责的组会。')
        if meeting['status'] != 'published':
            abort(409, '只有已发布的组会可以标记结束。')
        if meeting['end_at'] > now():
            abort(409, '会议时间尚未结束，请在会后办理。')
        db.execute("UPDATE meetings SET status='ended' WHERE id=%s", (meeting_id,))
    flash('组会已结束，已交汇报和 PPT 已锁定。会中记录继续保留，可核对出勤并整理归档。', 'success')
    return redirect(url_for('meetings.detail', meeting_id=meeting_id))


@bp.get('/api/meetings/<int:meeting_id>/delete-preview')
@login_required
def delete_preview(meeting_id):
    meeting = cleanup_meeting(meeting_id)
    return cleanup_preview(get_db(), meeting)


@bp.post('/meetings/<int:meeting_id>/delete')
@login_required
def delete(meeting_id):
    cleanup_meeting(meeting_id)
    confirmation = request.form.get('confirmation')
    if not confirmation:
        abort(400, '请先核对删除范围并确认。')
    with schedule_transaction(meeting_id) as db:
        meeting = cleanup_meeting(meeting_id)
        files = delete_meeting_records(db, meeting, confirmation)
    remove_meeting_files(files)
    flash('这场模拟组会及关联记录已删除。', 'success')
    return redirect('/meetings')


@bp.get('/history')
@login_required
def history():
    db = get_db()
    from .mentorship import advisees,is_student_mentor
    guiding = is_student_mentor(g.user)
    if g.user['role']=='teacher':
        students=db.execute("SELECT id,name FROM users WHERE role='student' ORDER BY id").fetchall()
        default=students[0]['id'] if students else g.user['id']
    elif guiding:
        students=[dict(id=g.user['id'],name=g.user['name']+'（本人）')]+[dict(id=r['id'],name=r['name']) for r in advisees(g.user['id'])]
        default=g.user['id']
    else:
        students=[];default=g.user['id']
    try:selected=int(request.args.get('student',default))
    except ValueError:abort(400,'请选择有效的学生。')
    if selected!=g.user['id'] and selected not in {u['id'] for u in students}:
        abort(403,'不能回查该学生的汇报。')
    private_history=g.user['role']=='teacher' or selected==g.user['id']
    reports = db.execute('''SELECT r.*,m.title meeting_title,m.start_at,m.status,
        (SELECT COUNT(*) FROM comments c WHERE c.report_id=r.id) comment_count
        FROM reports r JOIN meetings m ON m.id=r.meeting_id
        WHERE r.author_id=%s ORDER BY m.start_at DESC,r.id DESC''', (selected,)).fetchall()
    tasks = db.execute('''SELECT t.*,r.meeting_id,m.title meeting_title FROM tasks t
        JOIN comments c ON c.id=t.comment_id JOIN reports r ON r.id=c.report_id
        JOIN meetings m ON m.id=r.meeting_id WHERE t.owner_id=%s ORDER BY t.due_date,t.id''',
        (selected,)).fetchall() if private_history else []
    if not private_history:
        for report in reports: report['comment_count']=0
    literature = db.execute('''SELECT l.*,r.title report_title,r.meeting_id,m.title meeting_title,m.start_at
        FROM report_literature l JOIN reports r ON r.id=l.report_id JOIN meetings m ON m.id=r.meeting_id
        WHERE r.author_id=%s ORDER BY m.start_at DESC,l.id''', (selected,)).fetchall()
    return page('history.html', students=students, selected=selected, reports=reports, tasks=tasks, literature=literature,can_choose_students=g.user['role']=='teacher' or guiding,guidance_view=not private_history)
