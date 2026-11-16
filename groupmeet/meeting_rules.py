"""Current all-group membership and serialized publication of meeting commitments."""
from contextlib import contextmanager
from datetime import datetime,timedelta
from flask import abort,flash
from .db import get_db,transaction


@contextmanager
def schedule_transaction(meeting_id=None):
    # A single-group instance uses the existing singleton as its write mutex.
    # Always lock it before a meeting row, matching registration/student changes.
    from .registration import settings
    with transaction() as db:
        settings(lock=True)
        if meeting_id is not None:
            db.execute('SELECT id FROM meetings WHERE id=%s FOR UPDATE',(meeting_id,))
        yield db


def roster_changes(meeting):
    if meeting['meeting_type']!='all' or meeting['status']!='collecting':return []
    active={u['id']:u['name'] for u in get_db().execute("SELECT id,name FROM users WHERE account_status='active'")}
    invited={r['user_id']:r for r in get_db().execute('SELECT i.user_id,i.required,u.name FROM invitations i JOIN users u ON u.id=i.user_id WHERE i.meeting_id=%s',(meeting['id'],))}
    changes=[dict(user_id=uid,name=name,change='新增在组成员') for uid,name in active.items() if uid not in invited]
    changes += [dict(user_id=uid,name=r['name'],change='已休学或离组') for uid,r in invited.items() if uid not in active]
    changes += [dict(user_id=uid,name=r['name'],change='未设为必到') for uid,r in invited.items() if uid in active and not r['required']]
    return changes


def check_roster(meeting):
    if roster_changes(meeting):
        abort(409,'全组成员或必到设置已变化，请更新征集名单并重新填写空闲后再发布。')


def overlapping(invited,required,start,end,exclude_id=None):
    ids=sorted(set(invited));required=set(required)
    if not ids:return []
    rows=get_db().execute('''SELECT i.user_id,u.name,m.id meeting_id,m.title,m.start_at,m.end_at,i.required
        FROM invitations i JOIN meetings m ON m.id=i.meeting_id JOIN users u ON u.id=i.user_id
        WHERE m.status='published' AND m.start_at<%s AND m.end_at>%s AND m.id!=%s
        AND i.user_id IN ('''+','.join(['%s']*len(ids))+') ORDER BY m.start_at,m.id,i.user_id',
        (end,start,exclude_id or 0,*ids)).fetchall()
    return [dict(row,hard=row['user_id'] in required and bool(row['required'])) for row in rows]


def check_conflicts(invited,required,start,end,exclude_id=None):
    rows=overlapping(invited,required,start,end,exclude_id)
    hard=[r for r in rows if r['hard']]
    if hard:
        detail='；'.join(f"{r['name']}：{r['title']}（{r['start_at'].replace('T',' ')[:16]}—{r['end_at'][11:16]}）" for r in hard[:5])
        abort(409,'必到人员与其他已发布组会时间冲突，不能发布或改期。'+detail)
    return rows


def warn_conflicts(rows):
    if rows:
        names='、'.join(dict.fromkeys(r['name'] for r in rows))
        flash('受邀时间重叠提醒：'+names+'在其他已发布组会也受邀，请协调实际参会；本次未改变已有安排。','warning')


def slot_conflicts(invited,required,ranges,exclude_id):
    from .scheduling import _slot,_clock
    if not ranges:return {},{},[]
    first=min(r['date'] for r in ranges)+'T00:00:00'
    last=(datetime.fromisoformat(max(r['date'] for r in ranges))+timedelta(days=1)).isoformat(timespec='seconds')
    rows=overlapping(invited,required,first,last,exclude_id)
    blocked={};reasons={}
    for row in rows:
        if not row['hard']:continue
        start=datetime.fromisoformat(row['start_at']);end=datetime.fromisoformat(row['end_at']);uid=row['user_id']
        for block in ranges:
            base=datetime.fromisoformat(block['date'])
            for i in range(_slot(block['start']),_slot(block['end'],allow_end=True)):
                left=base+timedelta(minutes=30*i)
                if left<end and left+timedelta(minutes=30)>start:
                    value=_clock(i);day=block['date']
                    blocked.setdefault(uid,{}).setdefault(day,set()).add(value)
                    reasons.setdefault(uid,{}).setdefault(day,{}).setdefault(value,set()).add('meeting')
    return blocked,reasons,rows


def window_warnings(rows,date,start,end):
    from .scheduling import _slot
    left=datetime.fromisoformat(date)+timedelta(minutes=_slot(start)*30)
    right=datetime.fromisoformat(date)+timedelta(minutes=_slot(end,allow_end=True)*30)
    return [r for r in rows if not r['hard'] and datetime.fromisoformat(r['start_at'])<right and datetime.fromisoformat(r['end_at'])>left]


def meeting_conflicts(meeting):
    people=get_db().execute('SELECT user_id,required FROM invitations WHERE meeting_id=%s',(meeting['id'],)).fetchall()
    return overlapping([p['user_id'] for p in people],[p['user_id'] for p in people if p['required']],meeting['start_at'],meeting['end_at'],meeting['id'])
