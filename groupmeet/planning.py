"""Versioned availability collection and server-recomputed publication."""
import json
from datetime import datetime, timedelta
from flask import Blueprint, abort, flash, g, redirect, request
from . import now
from .auth import login_required
from .db import get_db, transaction
from .services import get_meeting, can_manage_meeting, required_text
from .scheduling import recommend, _slot, _clock
from .ui import page
from .meeting_rules import schedule_transaction,check_roster,roster_changes,check_conflicts,warn_conflicts,slot_conflicts,window_warnings
from .affairs import manager, times

bp=Blueprint('planning',__name__)


def users():
    from .mentorship import with_roles
    return with_roles(get_db().execute("SELECT id,name,role,study_level,direction_id,mentor_type,academic_title FROM users WHERE account_status='active' ORDER BY id").fetchall())


def config():
    try:
        ranges=json.loads(request.form.get('ranges','[]'))
        duration=int(request.form.get('duration_minutes',''))
        deadline=datetime.fromisoformat(request.form.get('deadline',''))
        if deadline.tzinfo or deadline.isoformat(timespec='seconds')<=now() or not isinstance(ranges,list) or not 1<=len(ranges)<=50:
            raise ValueError
        invited={int(v) for v in request.form.getlist('invited')}
        required={int(v) for v in request.form.getlist('required')}
        reporters={int(v) for v in request.form.getlist('reporter')}
        ppt={int(v) for v in request.form.getlist('ppt_required')}
        members=users()
        if not invited or not invited<={u['id'] for u in members} or not required<=invited or not reporters<=invited or not ppt<=reporters or not reporters<={u['id'] for u in members if u['role']=='student'}:
            raise ValueError
        if duration>480: raise ValueError
        normalized=[]
        for r in ranges:
            date=datetime.strptime(r['date'],'%Y-%m-%d').date().isoformat()
            start,end=_slot(r['start']),_slot(r['end'],allow_end=True)
            if end<=start or end==48 or date+'T'+r['start']+':00'<=deadline.isoformat(timespec='seconds'):
                raise ValueError
            normalized.append(dict(date=date,start=_clock(start),end=_clock(end)))
        recommend(normalized,duration,sorted(invited),sorted(required),{})
    except (ValueError,TypeError,KeyError):
        abort(400,'请检查候选范围、时长、截止时间和参会名单；截止时间须在候选开始前，时间按30分钟划分。')
    return normalized,duration,deadline.isoformat(timespec='seconds'),sorted(invited),required,reporters,ppt


def current_round(mid):
    row=get_db().execute('SELECT * FROM availability_rounds WHERE meeting_id=%s ORDER BY id DESC LIMIT 1',(mid,)).fetchone()
    if not row: abort(404,'本场没有空闲征集。')
    return row


def check_round(row):
    try: valid=int(request.form.get('round_id',''))==row['id']
    except ValueError: valid=False
    if not valid: abort(409,'征集设置已更新，请刷新后重新填写。')


def slots(ranges):
    days={}
    for r in ranges:
        days.setdefault(r['date'],set()).update(_clock(s) for s in range(_slot(r['start']),_slot(r['end'],allow_end=True)))
    return {d:sorted(v) for d,v in sorted(days.items())}


def calculation(mid,row):
    people=get_db().execute('SELECT i.*,u.name,u.role,u.account_status,u.mentor_type,u.academic_title FROM invitations i JOIN users u ON u.id=i.user_id WHERE meeting_id=%s ORDER BY u.id',(mid,)).fetchall()
    excluded=[dict(user_id=p['user_id'],name=p['name'],account_status=p['account_status']) for p in people if p['account_status']!='active']
    people=[p for p in people if p['account_status']=='active'];ids=[p['user_id'] for p in people]
    answers=get_db().execute('SELECT * FROM availability_answers WHERE round_id=%s',(row['id'],)).fetchall()
    availability={r['user_id']:json.loads(r['free_json']) for r in answers if r['user_id'] in ids}
    from .busy import blocked_slots
    ranges=json.loads(row['ranges_json']);blocked,reasons=blocked_slots(ids,ranges)
    required=[p['user_id'] for p in people if p['required']]
    meetings_blocked,meetings_reasons,overlaps=slot_conflicts(ids,required,ranges,mid)
    for uid,days in meetings_blocked.items():
        for day,values in days.items():
            blocked.setdefault(uid,{})[day]=sorted(set(blocked.get(uid,{}).get(day,[]))|values)
            for value in values:reasons.setdefault(uid,{}).setdefault(day,{}).setdefault(value,set()).update(meetings_reasons[uid][day][value])
    result=recommend(ranges,row['duration_minutes'],ids,[p['user_id'] for p in people if p['required']],availability,blocked) if people else dict(formal=[],coordination=[],unfilled=[])
    result['excluded']=excluded
    result['roster_changes']=roster_changes(get_meeting(mid))
    for candidate in result['formal']+result['coordination']:
        candidate['busy_reasons']={}
        candidate['meeting_warnings']=window_warnings(overlaps,candidate['date'],candidate['start'],candidate['end'])
        for uid in ids:
            kinds=set()
            for slot in range(_slot(candidate['start']),_slot(candidate['end'],allow_end=True)):
                kinds.update(reasons.get(uid,{}).get(candidate['date'],{}).get(_clock(slot),set()))
            if kinds:candidate['busy_reasons'][uid]=sorted(kinds)
    return people,availability,result


def write_round(db,mid,cfg):
    ranges,duration,deadline,invited,required,reporters,ppt=cfg
    from .directions import audience
    grouping=audience(invited,required,get_meeting(mid))
    from .recording import choose_recorder
    meeting=get_meeting(mid)
    recorder_id=choose_recorder(set(invited),meeting['organizer_id'],meeting['recorder_id'])
    db.execute('UPDATE meetings SET direction_id=%s,meeting_type=%s,direction_ids_json=%s WHERE id=%s',(grouping['direction_id'],grouping['meeting_type'],grouping['direction_ids_json'],mid))
    db.execute('UPDATE meetings SET recorder_id=%s WHERE id=%s',(recorder_id,mid))
    db.execute('DELETE FROM invitations WHERE meeting_id=%s',(mid,))
    db.executemany('INSERT INTO invitations (meeting_id,user_id,required,reporter,ppt_required) VALUES (%s,%s,%s,%s,%s)',[(mid,u,int(u in required),int(u in reporters),int(u in ppt)) for u in invited])
    db.execute('INSERT INTO availability_rounds (meeting_id,ranges_json,duration_minutes,deadline,created_at) VALUES (%s,%s,%s,%s,%s)',(mid,json.dumps(ranges),duration,deadline,now()))


@bp.route('/meetings/collect',methods=['GET','POST'])
@login_required
def create():
    from .mentorship import can_organize
    if not can_organize(g.user): abort(403,'只有教师、在组博士和获授权的在组硕士可以发起排期。')
    if request.method=='POST':
        title=required_text('title','组会名称',120);location=required_text('location','地点',120);cfg=config()
        names,affiliations=request.form.getlist('guest_name'),request.form.getlist('guest_affiliation')
        if len(names)!=len(affiliations) or len(names)>10: abort(400,'校外专家最多10位，请完整填写。')
        guests=[]
        for name,affiliation in zip(names,affiliations):
            name,affiliation=name.strip(),affiliation.strip()
            if not name and not affiliation: continue
            if not name or len(name)>80 or len(affiliation)>120 or not name.isprintable() or (affiliation and not affiliation.isprintable()): abort(400,'专家姓名或单位无效。')
            guests.append((name,affiliation))
        start=cfg[0][0]['date']+'T'+cfg[0][0]['start']+':00'
        end=(datetime.fromisoformat(start)+timedelta(minutes=cfg[1])).isoformat(timespec='seconds')
        from .directions import audience
        grouping=audience(cfg[3],cfg[4])
        with schedule_transaction() as db:
            if not can_organize(db.execute('SELECT * FROM users WHERE id=%s',(g.user['id'],)).fetchone()):
                abort(403,'当前账号已无组织权限。')
            mid=db.execute("INSERT INTO meetings (title,location,organizer_id,publisher_id,status,start_at,end_at,created_at,direction_id) VALUES (%s,%s,%s,%s,'collecting',%s,%s,%s,%s)",(title,location,g.user['id'],g.user['id'],start,end,now(),grouping['direction_id'])).lastrowid
            write_round(db,mid,cfg)
            if guests: db.executemany('INSERT INTO meeting_guests (meeting_id,name,affiliation) VALUES (%s,%s,%s)',[(mid,n,a) for n,a in guests])
            from .notifications import collection_event
            collection_event(db, mid)
        flash('空闲征集已创建，请参会成员填写时间。','success')
        return redirect(f'/meetings/{mid}/schedule')
    from .directions import meeting_context
    return page('schedule.html',users=users(),meeting=None,**meeting_context())


@bp.get('/meetings/<int:meeting_id>/schedule')
@login_required
def detail(meeting_id):
    from .directions import choices
    meeting=get_meeting(meeting_id);row=current_round(meeting_id)
    people,availability,result=calculation(meeting_id,row)
    return page('schedule.html',meeting=meeting,round=row,ranges=json.loads(row['ranges_json']),slots=slots(json.loads(row['ranges_json'])),
                directions=choices(),users=users() if can_manage_meeting(g.user['id'],meeting_id) else [],people=people,
                own_answer=availability.get(g.user['id']),submitted=len(availability),result=result,
                can_manage=can_manage_meeting(g.user['id'],meeting_id),
                can_publish=not result['excluded'] and not result['roster_changes'] and (len(availability)==len(people) or row['deadline']<=now()),
                can_answer=meeting['status']=='collecting' and row['deadline']>now() and any(p['user_id']==g.user['id'] for p in people))


@bp.post('/meetings/<int:meeting_id>/round')
@login_required
def change_round(meeting_id):
    cfg=config()
    with schedule_transaction(meeting_id) as db:
        meeting=get_meeting(meeting_id);manager(meeting_id);check_round(current_round(meeting_id))
        if meeting['status']!='collecting': abort(409,'只能调整待排期的征集设置。')
        write_round(db,meeting_id,cfg)
        from .notifications import collection_event
        collection_event(db, meeting_id)
    flash('征集设置已更新，当前答卷重新待填写，旧版本留存。','success')
    return redirect(f'/meetings/{meeting_id}/schedule')


@bp.post('/meetings/<int:meeting_id>/availability')
@login_required
def answer(meeting_id):
    if g.user['account_status']!='active':abort(403,'休学期间不参加新的排期征集。')
    with transaction(('meetings',meeting_id)) as db:
        meeting=get_meeting(meeting_id);row=current_round(meeting_id);check_round(row)
        if meeting['status']!='collecting' or row['deadline']<=now(): abort(409,'征集已截止或会议已发布。')
        if not db.execute('SELECT 1 FROM invitations WHERE meeting_id=%s AND user_id=%s',(meeting_id,g.user['id'])).fetchone(): abort(403,'只有本场参会成员可以填写。')
        allowed=slots(json.loads(row['ranges_json']))
        try:
            free=json.loads(request.form.get('free_slots',''))
            if not isinstance(free,dict) or not set(free)<=set(allowed): raise ValueError
            for date,values in free.items():
                if not isinstance(values,list) or any(not isinstance(v,str) for v in values) or len(values)!=len(set(values)) or not set(values)<=set(allowed[date]): raise ValueError
        except (ValueError,TypeError): abort(400,'填写时间必须在本轮候选范围内。')
        db.execute('''INSERT INTO availability_answers (round_id,user_id,free_json,submitted_at) VALUES (%s,%s,%s,%s)
            ON DUPLICATE KEY UPDATE free_json=VALUES(free_json),submitted_at=VALUES(submitted_at)''',(row['id'],g.user['id'],json.dumps(free),now()))
    flash('空闲时间已提交。','success')
    return redirect(f'/meetings/{meeting_id}/schedule')


@bp.post('/meetings/<int:meeting_id>/publish-candidate')
@login_required
def publish(meeting_id):
    with schedule_transaction(meeting_id) as db:
        meeting=get_meeting(meeting_id);manager(meeting_id);row=current_round(meeting_id);check_round(row)
        if meeting['status']!='collecting': abort(409,'本场不在待排期状态。')
        check_roster(meeting)
        people,availability,result=calculation(meeting_id,row)
        if result['excluded']:abort(409,'参会名单中有休学或离组成员，请更新征集名单后重新计算。')
        if len(availability)!=len(people) and row['deadline']>now(): abort(409,'请等待全员提交或填写截止。')
        candidate=next((w for w in result['formal'] if w['date']==request.form.get('date') and w['start']==request.form.get('start')),None)
        if not candidate: abort(409,'该时段不是当前正式候选，请重新计算。')
        start=candidate['date']+'T'+candidate['start']+':00'
        end=(datetime.fromisoformat(start)+timedelta(minutes=row['duration_minutes'])).isoformat(timespec='seconds')
        if start<=now() or request.form.get('confirmed')!='yes': abort(400,'请确认导师、必到人员及线下专家时间，不能发布已过时段。')
        warnings=check_conflicts([p['user_id'] for p in people],[p['user_id'] for p in people if p['required']],start,end,meeting_id)
        db.execute("UPDATE meetings SET start_at=%s,end_at=%s,status='published',schedule_source='scheduled',publisher_id=%s WHERE id=%s",(start,end,g.user['id'],meeting_id))
        from .notifications import meeting_event
        from .agenda import publish as publish_agenda
        publish_agenda(db,meeting_id)
        meeting_event(db, meeting_id, 'published', '组会已发布', f'{meeting["title"]}：{start[:16].replace("T", " ")}。')
    warn_conflicts(warnings)
    flash('正式候选已复核并发布，名单与材料要求已固定。','success')
    return redirect(f'/meetings/{meeting_id}')


@bp.post('/meetings/<int:meeting_id>/manual-publish')
@login_required
def manual(meeting_id):
    start,end=times()
    with schedule_transaction(meeting_id) as db:
        meeting=get_meeting(meeting_id);manager(meeting_id);check_round(current_round(meeting_id))
        if meeting['status']!='collecting': abort(409,'只能手工确认待排期的组会。')
        check_roster(meeting)
        if calculation(meeting_id,current_round(meeting_id))[2]['excluded']:abort(409,'名单含休学或离组成员，请先更新征集名单。')
        if request.form.get('confirmed')!='yes': abort(400,'请先线下协调并确认必到人员及专家时间。')
        people=get_db().execute('SELECT user_id,required FROM invitations WHERE meeting_id=%s',(meeting_id,)).fetchall()
        warnings=check_conflicts([p['user_id'] for p in people],[p['user_id'] for p in people if p['required']],start,end,meeting_id)
        reason=required_text('coordination_reason','线下协调原因',2000)
        if request.form.get('coordination_confirmed')!='yes':abort(400,'请核对必到未填写情况及会议时长差异，并明确确认。')
        round=current_round(meeting_id)
        answered={r['user_id'] for r in db.execute('SELECT user_id FROM availability_answers WHERE round_id=%s',(round['id'],))}
        missing=[r['name'] for r in db.execute('SELECT i.user_id,u.name FROM invitations i JOIN users u ON u.id=i.user_id WHERE i.meeting_id=%s AND i.required=1 ORDER BY i.user_id',(meeting_id,)) if r['user_id'] not in answered]
        actual_minutes=(datetime.fromisoformat(end)-datetime.fromisoformat(start)).total_seconds()/60
        old=dict(duration_minutes=round['duration_minutes'],required_unfilled_names=missing,round_id=round['id'])
        new=dict(duration_minutes=actual_minutes,required_unfilled_names=missing,start_at=start,end_at=end,round_id=round['id'])
        db.execute("INSERT INTO meeting_audit (meeting_id,kind,old_json,new_json,reason,operator_id,created_at) VALUES (%s,'manual_publish',%s,%s,%s,%s,%s)",(meeting_id,json.dumps(old,ensure_ascii=False),json.dumps(new,ensure_ascii=False),reason,g.user['id'],now()))
        db.execute("UPDATE meetings SET start_at=%s,end_at=%s,status='published',schedule_source='manual',publisher_id=%s WHERE id=%s",(start,end,g.user['id'],meeting_id))
        from .notifications import meeting_event
        from .agenda import publish as publish_agenda
        publish_agenda(db,meeting_id)
        meeting_event(db, meeting_id, 'published', '组会已发布', f'{meeting["title"]}：{start[:16].replace("T", " ")}。')
    warn_conflicts(warnings)
    flash('线下协调时间已作为人工确认安排发布。','success')
    return redirect(f'/meetings/{meeting_id}')
