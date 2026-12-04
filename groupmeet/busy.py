"""Own course/travel schedules and known conflicts for 30-minute meeting windows."""
from datetime import date,datetime,time,timedelta
from flask import Blueprint,abort,flash,g,redirect,request
from . import now,today
from .auth import login_required
from .db import get_db,transaction
from .ui import page

bp=Blueprint('busy',__name__)
KINDS={'course':'上课／授课','travel':'出差','other':'其他日程'}


def validate(fields):
    kind=fields.get('kind','');title=fields.get('title','').strip()
    if kind not in KINDS or not title or len(title)>120 or not title.isprintable():abort(400,'请选择日程类型并填写名称，名称最多120字。')
    weekly=fields.get('repeat_weekly') in ('1','yes',True,1)
    try:
        start=datetime.fromisoformat(fields.get('start_at',''));end=datetime.fromisoformat(fields.get('end_at',''))
        if start.tzinfo or end.tzinfo or start>=end:raise ValueError
        weekday=int(fields.get('weekday','')) if weekly else None
        if weekly and (weekday not in range(7) or start.time()>=end.time()):raise ValueError
        if weekly and (end.date()-start.date()).days>370:raise ValueError
        if weekly and start.date()+timedelta(days=(weekday-start.date().weekday())%7)>end.date():raise ValueError
    except (ValueError,TypeError):abort(400,'请检查起止时间；每周重复须选择星期和有效的同日上课时间，日期范围最多一年。')
    return dict(kind=kind,title=title,repeat_weekly=int(weekly),weekday=weekday,start_at=start.isoformat(timespec='seconds'),end_at=end.isoformat(timespec='seconds'))


@bp.get('/busy')
@login_required
def index():
    rows=get_db().execute('SELECT * FROM busy_periods WHERE user_id=%s ORDER BY start_at DESC,id DESC',(g.user['id'],)).fetchall()
    return page('busy.html',records=rows,term_dates=term_dates(),meeting_conflicts=own_meeting_conflicts(rows))


def term_dates():
    current=date.fromisoformat(today());year=current.year
    if current.month>=8:return [f'{year}-09-01',f'{year+1}-01-31']
    if current.month==1:return [f'{year-1}-09-01',f'{year}-01-31']
    return [f'{year}-02-01',f'{year}-07-31']


def overlaps(row,start,end):
    first=datetime.fromisoformat(row['start_at']);last=datetime.fromisoformat(row['end_at'])
    if not row['repeat_weekly']:return first<end and last>start
    day=max(first.date(),start.date());day+=timedelta(days=(row['weekday']-day.weekday())%7)
    while day<=min(last.date(),end.date()):
        if datetime.combine(day,first.time())<end and datetime.combine(day,last.time())>start:return True
        day+=timedelta(days=7)
    return False


def own_meeting_conflicts(periods):
    meetings=get_db().execute("SELECT m.id,m.title,m.start_at,m.end_at FROM meetings m JOIN invitations i ON i.meeting_id=m.id WHERE i.user_id=%s AND m.status='published' AND m.end_at>%s ORDER BY m.start_at",(g.user['id'],now())).fetchall()
    result=[]
    for meeting in meetings:
        kinds=sorted({row['kind'] for row in periods if overlaps(row,datetime.fromisoformat(meeting['start_at']),datetime.fromisoformat(meeting['end_at']))})
        if kinds:result.append(dict(meeting,kinds=kinds))
    return result


@bp.post('/busy')
@bp.post('/busy/<int:period_id>')
@login_required
def save(period_id=None):
    from .meeting_rules import schedule_transaction
    with schedule_transaction() as db:
        db.execute('SELECT id FROM users WHERE id=%s FOR UPDATE',(g.user['id'],))
        old=db.execute('SELECT * FROM busy_periods WHERE id=%s FOR UPDATE',(period_id,)).fetchone() if period_id else None
        if period_id and not old:abort(404,'日程记录不存在。')
        if old and old['user_id']!=g.user['id']:abort(403,'只能维护自己的日程。')
        action=request.form.get('action','save')
        if action=='delete' and old:db.execute('DELETE FROM busy_periods WHERE id=%s',(period_id,))
        elif action=='save':
            row=validate(request.form);keys=('kind','title','repeat_weekly','weekday','start_at','end_at');values=tuple(row[k] for k in keys)
            if old:db.execute('UPDATE busy_periods SET kind=%s,title=%s,repeat_weekly=%s,weekday=%s,start_at=%s,end_at=%s,updated_at=%s WHERE id=%s',(*values,now(),period_id))
            else:db.execute('INSERT INTO busy_periods (kind,title,repeat_weekly,weekday,start_at,end_at,user_id,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)',(*values,g.user['id'],now(),now()))
        else:abort(400,'无效操作。')
    flash('日程已删除。' if action=='delete' else '日程已保存，排期将按最新记录检查冲突。','success')
    return redirect('/busy')


def blocked_slots(invited,ranges):
    """Return unavailable half-hour starts and kind labels; never expose private titles."""
    from .scheduling import _slot,_clock
    days={}
    for block in ranges:days.setdefault(block['date'],set()).update(_clock(i) for i in range(_slot(block['start']),_slot(block['end'],allow_end=True)))
    if not invited or not days:return {},{}
    rows=get_db().execute('SELECT * FROM busy_periods WHERE user_id IN ('+','.join(['%s']*len(invited))+') AND end_at>=%s AND start_at<=%s',(*invited,min(days)+'T00:00:00',max(days)+'T23:59:59')).fetchall()
    blocked={};reasons={}
    for row in rows:
        first=datetime.fromisoformat(row['start_at']);last=datetime.fromisoformat(row['end_at']);uid=row['user_id']
        for key,times in days.items():
            day=date.fromisoformat(key)
            if not first.date()<=day<=last.date():continue
            if row['repeat_weekly']:
                if day.weekday()!=row['weekday']:continue
                start=datetime.combine(day,first.time());end=datetime.combine(day,last.time())
            else:start,end=first,last
            for value in times:
                slot=datetime.combine(day,time.fromisoformat(value))
                if slot<end and slot+timedelta(minutes=30)>start:
                    blocked.setdefault(uid,{}).setdefault(key,set()).add(value)
                    reasons.setdefault(uid,{}).setdefault(key,{}).setdefault(value,set()).add(row['kind'])
    return {uid:{day:sorted(times) for day,times in days.items()} for uid,days in blocked.items()},reasons
