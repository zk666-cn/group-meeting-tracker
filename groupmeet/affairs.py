"""Current schedule, leave evidence, actual attendance and checked archiving."""
import json
from datetime import datetime
from pathlib import Path
from flask import Blueprint, abort, current_app, flash, g, redirect, request, send_from_directory
from . import now
from .auth import login_required
from .db import get_db, transaction
from .files import prepare_upload
from .services import can_manage_meeting, get_material_status, get_meeting, required_text
from .ui import page
from .meeting_rules import schedule_transaction,check_conflicts,warn_conflicts,meeting_conflicts

bp = Blueprint('affairs', __name__)


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def audit_display(raw, kind, names):
    try:
        value=json.loads(raw) if isinstance(raw,str) else raw
    except (ValueError,TypeError):
        return [dict(label='记录',value='该记录暂无法显示')]
    if not isinstance(value,dict):return []
    if kind=='agenda':
        return [dict(label=str(i+1),value=names.get(str(e['user_id']),'轮空')+(' · PPT' if e['ppt'] else ''))
                for i,e in enumerate(value['entries'])]
    if kind=='location':return [dict(label='地点',value=value['location'])]
    if kind=='cancel':return [dict(label='状态',value={'collecting':'待排期','published':'已发布','cancelled':'已取消'}.get(value['status'],'—'))]
    if kind=='recorder':return [dict(label='记录人',value=names.get(str(value.get('recorder_id')),'未指定'))]
    if kind=='handover':return [dict(label='负责人',value=names.get(str(value.get('organizer_id')),'未登记'))]
    if kind=='manual_publish':
        result=[dict(label='会议时长',value=str(value.get('duration_minutes','')).removesuffix('.0')+'分钟'),dict(label='必到未填写',value='、'.join(value.get('required_unfilled_names',[])) or '无')]
        for key,label in [('start_at','开始时间'),('end_at','结束时间')]:
            if key in value:result.append(dict(label=label,value=str(value[key]).replace('T',' ')[:16]))
        return result
    if kind=='schedule':
        result=[]
        for key,label in [('start_at','开始时间'),('end_at','结束时间'),('revision','安排序号')]:
            if key in value:
                text=str(value[key]).replace('T',' ')[:16] if key!='revision' else '第'+str(value[key])+'次安排'
                result.append(dict(label=label,value=text))
        return result
    if kind=='arrival':return [dict(label='实际到场',value='已到场' if value.get('arrived') in (1,True) else '未到场' if value.get('arrived') in (0,False) else '未登记')]
    if kind=='leave':
        labels={'approved':'已准假','rejected':'未准假','pending':'待审批','withdrawn':'已撤销'}
        result=[dict(label='准假依据',value=labels.get(value.get('status'),'未登记'))]
        if value.get('teacher_note'):result.append(dict(label='审批说明',value=value['teacher_note']))
        return result
    return [dict(label='记录',value='已留痕')]


def manager(mid):
    if not can_manage_meeting(g.user['id'], mid):
        abort(403, '只能管理自己负责的组会。')


def teacher():
    if g.user['role'] != 'teacher':
        abort(403, '该操作仅限导师办理。')


def invited(mid, uid):
    row = get_db().execute('SELECT i.*,u.name,u.role FROM invitations i JOIN users u ON u.id=i.user_id WHERE i.meeting_id=%s AND i.user_id=%s', (mid, uid)).fetchone()
    if not row:
        abort(403, '该成员不在本场参会名单中。')
    return row


def revision(meeting):
    try:
        valid = int(request.form.get('schedule_revision', '')) == meeting['schedule_revision']
    except ValueError:
        valid = False
    if not valid:
        abort(409, '会议安排已改变，请刷新后按当前安排操作。')


def times():
    try:
        start, end = [datetime.fromisoformat(request.form.get(k, '')) for k in ('start_at','end_at')]
        if start.tzinfo or end.tzinfo or start >= end:
            raise ValueError
        from .services import validate_meeting_times
        validate_meeting_times(start, end)
        return start.isoformat(timespec='seconds'), end.isoformat(timespec='seconds')
    except ValueError:
        abort(400, '起止时间无效，结束时间须晚于开始时间。')


def attendance_rows(meeting):
    rows = get_db().execute('''SELECT i.user_id,u.name,u.role,a.arrived,a.checked_at,l.status leave_status
        FROM invitations i JOIN users u ON u.id=i.user_id
        LEFT JOIN attendance a ON a.meeting_id=i.meeting_id AND a.user_id=i.user_id AND a.schedule_revision=%s
        LEFT JOIN leaves l ON l.meeting_id=i.meeting_id AND l.user_id=i.user_id AND l.schedule_revision=%s
        WHERE i.meeting_id=%s ORDER BY u.id''', (meeting['schedule_revision'], meeting['schedule_revision'], meeting['id'])).fetchall()
    counts = dict(present=0, excused=0, absent=0, unchecked=0)
    for row in rows:
        category = 'unchecked' if row['arrived'] is None else 'present' if row['arrived'] else 'excused' if row['leave_status']=='approved' else 'absent'
        row['category'] = category
        counts[category] += 1
    return rows, counts


@bp.get('/meetings/<int:meeting_id>/affairs')
@login_required
def detail(meeting_id):
    meeting = get_meeting(meeting_id)
    db = get_db()
    people, counts = attendance_rows(meeting)
    leaves = db.execute('''SELECT l.*,u.name FROM leaves l JOIN users u ON u.id=l.user_id
        WHERE l.meeting_id=%s ORDER BY l.schedule_revision DESC,l.id''', (meeting_id,)).fetchall()
    for row in leaves:
        if g.user['role'] != 'teacher' and row['user_id'] != g.user['id']:
            row['reason'], row['teacher_note'] = '', ''
    can_manage = can_manage_meeting(g.user['id'], meeting_id)
    from .recording import context as recording_context
    recording=recording_context(meeting,can_manage)
    can_read_assets = can_manage or any(p['user_id']==g.user['id'] for p in people)
    assets = db.execute('SELECT id,original_name,size_bytes,created_at FROM meeting_assets WHERE meeting_id=%s ORDER BY id', (meeting_id,)).fetchall() if can_read_assets else []
    notes = db.execute('SELECT n.body,n.updated_at,u.name operator_name FROM meeting_notes n JOIN users u ON u.id=n.operator_id WHERE n.meeting_id=%s', (meeting_id,)).fetchone() if can_read_assets else None
    changes = db.execute('''SELECT x.*,u.name operator_name FROM meeting_audit x JOIN users u ON u.id=x.operator_id
        WHERE x.meeting_id=%s ORDER BY x.id''', (meeting_id,)).fetchall()
    corrections = db.execute('''SELECT c.*,u.name operator_name,s.name student_name FROM attendance_corrections c
        JOIN users u ON u.id=c.operator_id JOIN users s ON s.id=c.user_id WHERE c.meeting_id=%s ORDER BY c.id''', (meeting_id,)).fetchall() if g.user['role']=='teacher' else []
    names={str(u['id']):u['name'] for u in db.execute('SELECT id,name FROM users')} if changes or corrections else {}
    for row in [*changes,*corrections]:
        kind=row.get('kind',row.get('target'))
        row['old_display']=audit_display(row['old_json'],kind,names)
        row['new_display']=audit_display(row['new_json'],kind,names)
        row['display_reason']='会务分工调整，由博士生协助主持。' if row['reason']=='取消学生组织者后，由博士协助主持；原参会名单与材料保留。' else row['reason']
    archive = db.execute('SELECT snapshot_json,created_at FROM archive_records WHERE meeting_id=%s', (meeting_id,)).fetchone()
    materials = get_material_status(meeting_id)
    if not can_manage:
        if not recording['can_view_attendance']:
            people = [p for p in people if p['user_id'] == g.user['id']]
            counts = {key: sum(p['category'] == key for p in people) for key in counts}
        leaves = [l for l in leaves if l['user_id'] == g.user['id']]
        materials = [m for m in materials if m['user_id'] == g.user['id']]
        if archive:
            archive = dict(created_at=archive['created_at'])
    organizers = db.execute("SELECT u.id,u.name,u.role,u.study_level,u.mentor_type,u.academic_title FROM users u WHERE u.account_status='active' AND (u.role='teacher' OR (u.role='student' AND (u.study_level='博士' OR (u.study_level='硕士' AND u.master_organizer=1)))) ORDER BY id").fetchall() if g.user['role']=='teacher' else []
    from .mentorship import with_roles
    organizers=with_roles(organizers)
    return page('affairs.html', meeting_conflicts=meeting_conflicts(meeting),meeting=meeting, people=people, counts=counts, leaves=leaves,
                materials=materials, can_manage=can_manage,
                **recording,
                attendance_provisional=meeting['status']=='published',
                can_read_assets=can_read_assets, assets=assets, notes=notes, changes=changes,
                corrections=corrections, archive=archive, organizers=organizers)


@bp.post('/meetings/<int:meeting_id>/reschedule')
@login_required
def reschedule(meeting_id):
    start, end = times()
    reason = required_text('reason','改期原因',2000)
    with schedule_transaction(meeting_id) as db:
        meeting = get_meeting(meeting_id)
        manager(meeting_id); revision(meeting)
        if meeting['status'] != 'published' or meeting['start_at'] <= now() or start <= now():
            abort(409, '只能在会前调整已发布组会，且新时间必须在将来。')
        if request.form.get('confirmed') != 'yes':
            abort(400, '请确认已与导师及必到人员协调新时间。')
        if (start,end) != (meeting['start_at'],meeting['end_at']):
            people=db.execute('SELECT user_id,required FROM invitations WHERE meeting_id=%s',(meeting_id,)).fetchall()
            warnings=check_conflicts([p['user_id'] for p in people],[p['user_id'] for p in people if p['required']],start,end,meeting_id)
            old = dict(start_at=meeting['start_at'],end_at=meeting['end_at'],revision=meeting['schedule_revision'])
            new = dict(start_at=start,end_at=end,revision=meeting['schedule_revision']+1)
            db.execute("UPDATE meetings SET start_at=%s,end_at=%s,schedule_revision=schedule_revision+1,schedule_source='manual' WHERE id=%s", (start,end,meeting_id))
            db.execute("INSERT INTO meeting_audit (meeting_id,kind,old_json,new_json,reason,operator_id,created_at) VALUES (%s,'schedule',%s,%s,%s,%s,%s)", (meeting_id,dump(old),dump(new),reason,g.user['id'],now()))
            from .notifications import meeting_event
            from .agenda import publish as reset_agenda
            reset_agenda(db,meeting_id)
            meeting_event(db, meeting_id, f'rescheduled:{new["revision"]}', '组会时间已调整', f'{meeting["title"]}：{start[:16].replace("T", " ")}；旧请假不再适用于新安排，请重新确认。')
    if (start,end) != (meeting['start_at'],meeting['end_at']):warn_conflicts(warnings)
    flash('当前安排已更新；旧请假保留历史，请按新时间重新确认。','success')
    return redirect(f'/meetings/{meeting_id}/affairs')


@bp.post('/meetings/<int:meeting_id>/leave')
@login_required
def apply_leave(meeting_id):
    with transaction(('meetings',meeting_id)) as db:
        meeting=get_meeting(meeting_id); revision(meeting)
        invited(meeting_id,g.user['id'])
        if g.user['role']!='student': abort(403,'请假入口仅面向学生。')
        if meeting['status']!='published' or meeting['start_at']<=now(): abort(409,'只能在会前申请或修改请假。')
        row=db.execute('SELECT * FROM leaves WHERE meeting_id=%s AND schedule_revision=%s AND user_id=%s', (meeting_id,meeting['schedule_revision'],g.user['id'])).fetchone()
        action=request.form.get('action')
        if action=='withdraw':
            if not row or row['status']!='pending': abort(409,'只能撤销待审批申请。')
            db.execute("UPDATE leaves SET status='withdrawn',updated_at=%s WHERE id=%s",(now(),row['id']))
        elif action=='apply':
            reason=required_text('reason','请假说明',2000)
            if row and row['status'] not in {'pending','withdrawn'}: abort(409,'本次申请已经审批。')
            if row:
                db.execute("UPDATE leaves SET status='pending',reason=%s,updated_at=%s WHERE id=%s",(reason,now(),row['id']))
            else:
                db.execute("INSERT INTO leaves (meeting_id,schedule_revision,user_id,status,source,reason,teacher_note,created_at,updated_at) VALUES (%s,%s,%s,'pending','student_application',%s,'',%s,%s)",(meeting_id,meeting['schedule_revision'],g.user['id'],reason,now(),now()))
        else: abort(400,'不支持的请假操作。')
        from .notifications import send, teachers
        send(db, teachers(db), f'leave:{meeting_id}:{meeting["schedule_revision"]}:{g.user["id"]}:{action}:{now()}',
             '请假申请有更新', f'{g.user["name"]}更新了《{meeting["title"]}》的请假申请。', f'/meetings/{meeting_id}/affairs')
    flash('请假记录已更新。','success')
    return redirect(f'/meetings/{meeting_id}/affairs')


@bp.post('/meetings/<int:meeting_id>/leaves/<int:leave_id>/review')
@login_required
def review_leave(meeting_id,leave_id):
    teacher()
    with transaction(('meetings',meeting_id)) as db:
        meeting=get_meeting(meeting_id); revision(meeting)
        row=db.execute('SELECT * FROM leaves WHERE id=%s AND meeting_id=%s',(leave_id,meeting_id)).fetchone()
        if not row: abort(404,'申请不存在。')
        if meeting['status'] not in {'published','ended'} or row['schedule_revision']!=meeting['schedule_revision'] or row['status']!='pending': abort(409,'只能审批当前安排的待处理申请。')
        decision=request.form.get('decision')
        if decision not in {'approved','rejected'}: abort(400,'请选择同意或拒绝。')
        note=request.form.get('teacher_note','').strip()
        if len(note)>2000: abort(400,'审批说明过长。')
        db.execute('UPDATE leaves SET status=%s,teacher_note=%s,reviewer_id=%s,updated_at=%s WHERE id=%s',(decision,note,g.user['id'],now(),leave_id))
        from .notifications import send
        send(db, [row['user_id']], f'leave:{leave_id}:{decision}', '请假审批结果',
             f'《{meeting["title"]}》的请假已'+('同意。' if decision=='approved' else '拒绝。'), f'/meetings/{meeting_id}/affairs')
        if decision=='approved' and meeting['phase']=='before' and db.execute(
                'SELECT 1 FROM invitations WHERE meeting_id=%s AND user_id=%s AND reporter=1',(meeting_id,row['user_id'])).fetchone():
            send(db,[meeting['organizer_id']],f'leave:{leave_id}:agenda','汇报人获准请假',
                 '请打开本场组会调整汇报顺序、补位或设为轮空。',f'/meetings/{meeting_id}')
    flash('请假审批已保存。','success')
    return redirect(f'/meetings/{meeting_id}/affairs')


@bp.post('/meetings/<int:meeting_id>/attendance')
@login_required
def attendance(meeting_id):
    with transaction(('meetings',meeting_id)) as db:
        meeting=get_meeting(meeting_id);revision(meeting)
        from .recording import is_recorder
        if not (can_manage_meeting(g.user['id'],meeting_id) or is_recorder(meeting)):
            abort(403,'只有教师、本场负责人或在任记录人可以记录出勤。')
        if meeting['phase'] not in {'during','awaiting_end','ended'}:
            abort(409,'会议开始后即可记录出勤；归档后由导师办理更正。')
        try: uid=int(request.form.get('user_id',''))
        except ValueError: abort(400,'成员编号无效。')
        write_arrival(db, meeting, uid, request.form.get('arrived'))
    flash('实际到场已核对。','success')
    return redirect(f'/meetings/{meeting_id}/affairs')


@bp.post('/meetings/<int:meeting_id>/corrections')
@login_required
def correct(meeting_id):
    teacher(); reason=required_text('reason','更正或补录依据',2000)
    with transaction(('meetings',meeting_id)) as db:
        meeting=get_meeting(meeting_id);revision(meeting)
        try: uid=int(request.form.get('user_id',''))
        except ValueError: abort(400,'成员编号无效。')
        person=invited(meeting_id,uid);target=request.form.get('target');value=request.form.get('value')
        if value not in {'0','1'}: abort(400,'请选择有效的新值。')
        args=(meeting_id,meeting['schedule_revision'],uid)
        if target=='arrival':
            if meeting['status'] not in {'ended','archived'}: abort(409,'会后才能更正实际到场事实。')
            old=db.execute('SELECT arrived FROM attendance WHERE meeting_id=%s AND schedule_revision=%s AND user_id=%s',args).fetchone()
            new=dict(arrived=int(value))
            db.execute('''INSERT INTO attendance (meeting_id,schedule_revision,user_id,arrived,checked_by,checked_at)
                VALUES (%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE arrived=VALUES(arrived),checked_by=VALUES(checked_by),checked_at=VALUES(checked_at)''',(*args,int(value),g.user['id'],now()))
        elif target=='leave':
            if meeting['status'] not in {'published','ended','archived'} or person['role']!='student': abort(409,'当前不能补录或更正准假依据。')
            old=db.execute('SELECT * FROM leaves WHERE meeting_id=%s AND schedule_revision=%s AND user_id=%s',args).fetchone()
            new=dict(status='approved' if value=='1' else 'rejected',teacher_note=reason)
            if old:
                db.execute('UPDATE leaves SET status=%s,teacher_note=%s,reviewer_id=%s,updated_at=%s WHERE id=%s',(new['status'],reason,g.user['id'],now(),old['id']))
            else:
                db.execute('''INSERT INTO leaves (meeting_id,schedule_revision,user_id,status,source,reason,teacher_note,reviewer_id,created_at,updated_at)
                    VALUES (%s,%s,%s,%s,'teacher_record','会前口头准假依据补录',%s,%s,%s,%s)''',(*args,new['status'],reason,g.user['id'],now(),now()))
        else: abort(400,'到场事实与准假依据须分别办理。')
        db.execute('INSERT INTO attendance_corrections (meeting_id,schedule_revision,user_id,target,old_json,new_json,reason,operator_id,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)', (*args,target,dump(old),dump(new),reason,g.user['id'],now()))
    flash('更正已留痕保存，出勤类别已按当前依据重算。','success')
    return redirect(f'/meetings/{meeting_id}/affairs')


@bp.post('/meetings/<int:meeting_id>/archive')
@login_required
def archive(meeting_id):
    with transaction(('meetings',meeting_id)) as db:
        meeting=get_meeting(meeting_id);manager(meeting_id);revision(meeting)
        if meeting['status']!='ended': abort(409,'只能归档已结束的组会。')
        people,counts=attendance_rows(meeting)
        pending=db.execute("SELECT COUNT(*) FROM leaves WHERE meeting_id=%s AND schedule_revision=%s AND status='pending'",(meeting_id,meeting['schedule_revision'])).fetchone()[0]
        if counts['unchecked'] or pending: abort(409,'归档前须逐人核对出勤，并处理当前安排的待审批请假。')
        if request.form.get('confirmed')!='yes': abort(400,'请核对并确认材料清单，缺失项将带标记归档。')
        materials=get_material_status(meeting_id)
        snapshot=dict(schedule_revision=meeting['schedule_revision'],attendance=people,counts=counts,materials=materials)
        db.execute('INSERT INTO archive_records (meeting_id,snapshot_json,operator_id,created_at) VALUES (%s,%s,%s,%s)',(meeting_id,dump(snapshot),g.user['id'],now()))
        db.execute("UPDATE meetings SET status='archived' WHERE id=%s",(meeting_id,))
    flash('组会已归档，材料缺失及本次核对快照已保留。','success')
    return redirect(f'/meetings/{meeting_id}/affairs')


@bp.post('/meetings/<int:meeting_id>/handover')
@login_required
def handover(meeting_id):
    teacher();reason=required_text('reason','交接原因',2000)
    with transaction(('meetings',meeting_id)) as db:
        meeting=get_meeting(meeting_id)
        if meeting['status'] in {'archived','cancelled'}: abort(409,'已归档或取消的组会不能交接负责人。')
        try: uid=int(request.form.get('organizer_id',''))
        except ValueError: abort(400,'请选择有效组织者。')
        person=db.execute("SELECT * FROM users WHERE id=%s AND account_status='active' FOR UPDATE",(uid,)).fetchone()
        from .mentorship import can_organize
        if not person or not can_organize(person): abort(400,'接任者须为在组教师、博士生或获授权硕士。')
        if uid!=meeting['organizer_id']:
            db.execute('UPDATE meetings SET organizer_id=%s WHERE id=%s',(uid,meeting_id))
            db.execute("INSERT INTO meeting_audit (meeting_id,kind,old_json,new_json,reason,operator_id,created_at) VALUES (%s,'handover',%s,%s,%s,%s,%s)",(meeting_id,dump(dict(organizer_id=meeting['organizer_id'])),dump(dict(organizer_id=uid)),reason,g.user['id'],now()))
    flash('负责人已交接，后续会务按新负责人校验。','success')
    return redirect(f'/meetings/{meeting_id}/affairs')


def require_record_editor(meeting):
    from .recording import EDITABLE_RECORD_PHASES, is_recorder
    if not (can_manage_meeting(g.user['id'], meeting['id']) or is_recorder(meeting)):
        abort(403, '只有教师、本场负责人或在任记录人可以整理纪要与照片。')
    if meeting['phase'] not in EDITABLE_RECORD_PHASES:
        abort(409, '会议开始后可以整理纪要与照片，归档后保持只读。')


def write_arrival(db, meeting, uid, value):
    meeting_id = meeting['id']
    invited(meeting_id,uid)
    if value not in {'0','1'}: abort(400,'请明确核对是否实际到场。')
    db.execute('''INSERT INTO attendance (meeting_id,schedule_revision,user_id,arrived,checked_by,checked_at)
        VALUES (%s,%s,%s,%s,%s,%s) ON DUPLICATE KEY UPDATE arrived=VALUES(arrived),checked_by=VALUES(checked_by),checked_at=VALUES(checked_at)''', (meeting_id,meeting['schedule_revision'],uid,int(value),g.user['id'],now()))


def write_minutes(db, meeting_id, body):
    db.execute('''INSERT INTO meeting_notes (meeting_id,body,operator_id,updated_at) VALUES (%s,%s,%s,%s)
        ON DUPLICATE KEY UPDATE body=VALUES(body),operator_id=VALUES(operator_id),updated_at=VALUES(updated_at)''',(meeting_id,body,g.user['id'],now()))


@bp.post('/meetings/<int:meeting_id>/notes')
@login_required
def notes(meeting_id):
    body=request.form.get('body','').strip()
    if len(body)>10000: abort(400,'纪要最多10000字。')
    with transaction(('meetings',meeting_id)) as db:
        require_record_editor(get_meeting(meeting_id))
        write_minutes(db, meeting_id, body)
    flash('纪要已保存。','success')
    return redirect(f'/meetings/{meeting_id}/affairs')


@bp.post('/meetings/<int:meeting_id>/photos')
@login_required
def photo(meeting_id):
    return save_record(meeting_id, photos_only=True)


@bp.post('/meetings/<int:meeting_id>/record')
@login_required
def meeting_record(meeting_id):
    return save_record(meeting_id, photos_only=False)


def save_record(meeting_id, *, photos_only):
    from .meeting_cleanup import remove_meeting_files
    created, removed = [], []
    try:
        with transaction(('meetings', meeting_id)) as db:
            meeting = get_meeting(meeting_id)
            require_record_editor(meeting)
            if not photos_only:
                revision(meeting)
                for key in request.form:
                    if key.startswith('arrival_'):
                        uid = key[len('arrival_'):]
                        if not uid.isdecimal() or len(uid) > 10:
                            abort(400, '成员编号无效。')
                        write_arrival(db, meeting, int(uid), request.form[key])
                if 'body' in request.form:
                    body = request.form['body'].strip()
                    if len(body) > 10000:
                        abort(400, '纪要最多10000字。')
                    write_minutes(db, meeting_id, body)
                for aid in request.form.getlist('remove_photo'):
                    if not aid.isdecimal() or len(aid) > 15:
                        abort(400, '照片编号无效。')
                    args = (meeting_id, int(aid))
                    row = db.execute('SELECT stored_name FROM meeting_assets WHERE meeting_id=%s AND id=%s FOR UPDATE', args).fetchone()
                    if not row:
                        abort(409, '照片已移除或不属于本场组会，请刷新后重试。')
                    db.execute('DELETE FROM meeting_assets WHERE meeting_id=%s AND id=%s', args)
                    removed.append(row['stored_name'])
            uploads = [file for file in request.files.getlist('photo') if file.filename]
            if photos_only and not uploads:
                abort(400, '请选择照片。')
            for upload in uploads:
                if Path(upload.filename).suffix.lower() not in {'.jpg', '.jpeg', '.png'}:
                    abort(400, '照片仅支持 JPG 或 PNG。')
                prepared = prepare_upload(upload, 'result')
                target = Path(current_app.config['UPLOAD_FOLDER']) / prepared['stored']
                with target.open('xb') as stream:
                    created.append(target.name)
                    stream.write(prepared['content'])
                db.execute('INSERT INTO meeting_assets (meeting_id,stored_name,original_name,size_bytes,operator_id,created_at) VALUES (%s,%s,%s,%s,%s,%s)',(meeting_id,prepared['stored'],prepared['original'],len(prepared['content']),g.user['id'],now()))
    except BaseException:
        remove_meeting_files(created)
        raise
    remove_meeting_files(removed)
    flash('组会照片已保存。' if photos_only else '会议记录已保存。', 'success')
    return redirect(f'/meetings/{meeting_id}/affairs')


@bp.get('/meeting-assets/<int:asset_id>/preview', defaults={'preview': True})
@bp.get('/meeting-assets/<int:asset_id>/download')
@login_required
def download(asset_id, preview=False):
    row=get_db().execute('SELECT * FROM meeting_assets WHERE id=%s',(asset_id,)).fetchone()
    if not row: abort(404,'照片不存在。')
    if not can_manage_meeting(g.user['id'],row['meeting_id']): invited(row['meeting_id'],g.user['id'])
    response=send_from_directory(current_app.config['UPLOAD_FOLDER'],row['stored_name'],as_attachment=not preview,download_name=row['original_name'])
    response.headers['Cache-Control']='private, no-store';response.headers['X-Content-Type-Options']='nosniff'
    return response

def transfer_open_meetings(db, old_id, new_id, reason):
    """Called while holding the group publication lock during a permission change."""
    rows = db.execute("""SELECT id, title FROM meetings WHERE organizer_id=%s
        AND status IN ('draft','collecting','published') ORDER BY id FOR UPDATE""", (old_id,)).fetchall()
    for row in rows:
        db.execute('UPDATE meetings SET organizer_id=%s WHERE id=%s', (new_id, row['id']))
        db.execute("""INSERT INTO meeting_audit(meeting_id,kind,old_json,new_json,reason,operator_id,created_at)
            VALUES (%s,'handover',%s,%s,%s,%s,%s)""",
            (row['id'],dump(dict(organizer_id=old_id)),dump(dict(organizer_id=new_id)),reason,new_id,now()))
        from .notifications import meeting_event
        meeting_event(db,row['id'],'organizer-revoked','组会负责人已调整',f'《{row["title"]}》已由教师接管。')
    for template in db.execute('SELECT id,config_json FROM weekly_templates WHERE owner_id=%s FOR UPDATE',(old_id,)):
        config=json.loads(template['config_json'])
        config['invited']=sorted(set(config['invited'])|{new_id})
        config['required']=sorted(set(config['required'])|{new_id})
        db.execute('UPDATE weekly_templates SET owner_id=%s,enabled=0,last_error=%s,config_json=%s WHERE id=%s',
                   (new_id,'原负责人权限已撤销。请由教师核对参会名单后恢复或新建模板。',dump(config),template['id']))


@bp.post('/meetings/<int:meeting_id>/change')
@login_required
def change_meeting(meeting_id):
    reason = required_text('reason','变更原因',2000)
    action = request.form.get('action')
    if action not in {'location','cancel'}:
        abort(400,'请选择更换地点或取消本场。')
    with schedule_transaction(meeting_id) as db:
        meeting = get_meeting(meeting_id)
        manager(meeting_id)
        revision(meeting)
        if meeting['phase'] != 'before' and not (meeting['status']=='collecting' and action=='cancel'):
            abort(409,'只能在会前更换地点或取消组会。')
        if action=='location':
            if request.form.get('expected_location') != meeting['location']:
                abort(409,'地点已改变，请刷新后操作。')
            location=required_text('location','新地点',120)
            if location==meeting['location']:
                abort(400,'新地点与当前地点相同。')
            old,new=dict(location=meeting['location']),dict(location=location)
            db.execute('UPDATE meetings SET location=%s WHERE id=%s',(location,meeting_id))
            title='组会地点已调整'
            detail=f'《{meeting["title"]}》改到{location}。'
        else:
            if request.form.get('confirmed')!='yes':
                abort(400,'请明确确认取消本场。')
            old,new=dict(status=meeting['status']),dict(status='cancelled')
            db.execute("UPDATE meetings SET status='cancelled' WHERE id=%s",(meeting_id,))
            title='本场组会已取消'
            detail=f'《{meeting["title"]}》已取消。'
        audit_id=db.execute("""INSERT INTO meeting_audit(meeting_id,kind,old_json,new_json,reason,operator_id,created_at)
             VALUES (%s,%s,%s,%s,%s,%s,%s)""",(meeting_id,action,dump(old),dump(new),reason,g.user['id'],now())).lastrowid
        from .notifications import meeting_event
        meeting_event(db,meeting_id,f'change:{audit_id}',title,detail)
    flash(title+'。','success')
    return redirect(f'/meetings/{meeting_id}/affairs')

@bp.get('/api/meetings/<int:meeting_id>/previous/<int:student_id>')
@login_required
def previous_progress(meeting_id, student_id):
    """Return the last earlier report and its latest submissions for a current presenter."""
    if g.user['role'] != 'teacher':
        abort(403, '仅教师可查阅汇报人的事项结果。')
    meeting = get_meeting(meeting_id)
    db = get_db()
    if not db.execute('SELECT 1 FROM invitations WHERE meeting_id=%s AND user_id=%s AND reporter=1',
                      (meeting_id, student_id)).fetchone():
        abort(404, '该成员不是本场汇报人。')
    report = db.execute("""SELECT r.id,r.title,r.progress,m.start_at,m.title meeting_title,
            a.id ppt_id FROM reports r JOIN meetings m ON m.id=r.meeting_id
        LEFT JOIN attachments a ON a.report_id=r.id
        WHERE r.author_id=%s AND m.start_at<%s AND m.id<>%s
          AND m.status IN ('published','ended','archived') AND m.end_at<=%s
        ORDER BY m.start_at DESC,r.id DESC,a.id DESC LIMIT 1""",
        (student_id, meeting['start_at'], meeting_id, min(now(), meeting['start_at']))).fetchone()
    if not report:
        return dict(report=None, items=[])
    items = db.execute("""SELECT c.body advice,u.name teacher,t.id,t.title,t.requirement,t.status,
            s.body result,a.id attachment_id,a.original_name,v.body review,v.kind decision
        FROM comments c JOIN users u ON u.id=c.teacher_id
        LEFT JOIN tasks t ON t.comment_id=c.id AND t.owner_id=%s
        LEFT JOIN task_updates s ON s.id=(SELECT MAX(x.id) FROM task_updates x
            WHERE x.task_id=t.id AND x.kind='submit')
        LEFT JOIN attachments a ON a.update_id=s.id
        LEFT JOIN task_updates v ON v.submission_id=s.id AND v.task_id=t.id
        WHERE c.report_id=%s ORDER BY c.id,t.id""", (student_id, report['id'])).fetchall()
    return dict(report=report, items=items)
