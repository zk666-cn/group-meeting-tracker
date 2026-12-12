"""Per-user, transactional in-app notifications; no external delivery service."""
from datetime import date, timedelta
from flask import Blueprint, abort, g, redirect, request
from . import now, today
from .auth import login_required
from .db import get_db
from .ui import page

bp = Blueprint('notifications', __name__)


def send(db, users, key, title, body, url):
    ids = sorted(set(users))
    if ids:
        db.executemany('''INSERT IGNORE INTO notifications
            (user_id,event_key,title,body,target_url,created_at) VALUES (%s,%s,%s,%s,%s,%s)''',
            [(uid, key, title, body, url, now()) for uid in ids])


def teachers(db):
    return [r['id'] for r in db.execute("SELECT id FROM users WHERE role='teacher' AND account_status='active'")]


def meeting_event(db, mid, key, title, body):
    users = [r['user_id'] for r in db.execute('SELECT user_id FROM invitations WHERE meeting_id=%s', (mid,))]
    send(db, users, f'meeting:{mid}:{key}', title, body, f'/meetings/{mid}')


def collection_event(db, mid):
    meeting = db.execute('SELECT title FROM meetings WHERE id=%s', (mid,)).fetchone()
    round = db.execute('SELECT id,deadline FROM availability_rounds WHERE meeting_id=%s ORDER BY id DESC LIMIT 1', (mid,)).fetchone()
    users = [r['user_id'] for r in db.execute('SELECT user_id FROM invitations WHERE meeting_id=%s', (mid,))]
    send(db, users, f'meeting:{mid}:collect:{round["id"]}', '请填写组会空闲时间',
         f'{meeting["title"]}，请在{round["deadline"][:16].replace("T", " ")}前填写。名单或范围更新后需重新填写。', f'/meetings/{mid}/schedule')


def deadlines(uid):
    """Materialize due/overdue reminders on the recipient's next visit, once per due date."""
    db = get_db()
    tomorrow = (date.fromisoformat(today()) + timedelta(days=1)).isoformat()
    rows = db.execute("SELECT id,title,due_date FROM tasks WHERE owner_id=%s AND status IN ('pending','active') AND due_date<=%s", (uid, tomorrow))
    for task in rows:
        overdue = task['due_date'] < today()
        kind = 'overdue' if overdue else 'due'
        send(db, [uid], f'task:{task["id"]}:{kind}:{task["due_date"]}',
             '事项已逾期' if overdue else '事项即将截止',
             f'{task["title"]}，截止日期：{task["due_date"]}。', f'/tasks/{task["id"]}')
    upcoming = db.execute('''SELECT m.id,m.title,m.start_at,m.schedule_revision FROM meetings m
        JOIN invitations i ON i.meeting_id=m.id WHERE i.user_id=%s AND m.status='published'
        AND m.start_at>=%s AND m.start_at<=%s''', (uid, now(), (date.fromisoformat(today())+timedelta(days=1)).isoformat()+'T23:59:59'))
    for meeting in upcoming:
        send(db, [uid], f'meeting:{meeting["id"]}:soon:{meeting["schedule_revision"]}',
             '近期组会提醒', f'{meeting["title"]}：{meeting["start_at"][:16].replace("T", " ")}。', f'/meetings/{meeting["id"]}')


@bp.get('/notifications')
@login_required
def index():
    deadlines(g.user['id'])
    db = get_db()
    try:
        number = max(1, int(request.args.get('page', '1')))
    except ValueError:
        abort(400, '页码无效。')
    total = db.execute('SELECT COUNT(*) FROM notifications WHERE user_id=%s AND deleted_at IS NULL', (g.user['id'],)).fetchone()[0]
    number = min(number, max(1, (total + 19) // 20))
    rows = db.execute('''SELECT id,title,body,created_at,read_at,event_key FROM notifications
        WHERE user_id=%s AND deleted_at IS NULL ORDER BY
        CASE WHEN event_key LIKE '%%:due:%%' OR event_key LIKE '%%:overdue:%%' OR event_key LIKE '%%:soon:%%' THEN 1 ELSE 0 END,
        created_at DESC,id DESC LIMIT 20 OFFSET %s''', (g.user['id'], (number - 1) * 20)).fetchall()
    for row in rows:
        parts=row.pop('event_key').split(':')
        if len(parts)==4 and parts[0]=='meeting' and parts[2]=='agenda':
            from .agenda import read
            from .services import get_meeting
            mid, revision=int(parts[1]),int(parts[3])
            meeting=get_meeting(mid)
            version,entries,acknowledged=read(mid)
            approved=db.execute("SELECT 1 FROM leaves WHERE meeting_id=%s AND schedule_revision=%s AND user_id=%s AND status='approved'",
                                (mid,meeting['schedule_revision'],g.user['id'])).fetchone()
            if version==revision and meeting['phase']=='before' and g.user['account_status']=='active' and not approved and any(e['user_id']==g.user['id'] for e in entries):
                row['agenda_acknowledged']=str(g.user['id']) in acknowledged
                if not row['agenda_acknowledged']:
                    row['agenda_ack']=dict(meeting_id=mid,version=version)
    return page('notifications.html', notifications=rows, total=total, page=number, unread=unread_count())


def unread_count():
    return get_db().execute('SELECT COUNT(*) FROM notifications WHERE user_id=%s AND read_at IS NULL AND deleted_at IS NULL', (g.user['id'],)).fetchone()[0]


@bp.get('/api/notifications/count')
@login_required
def count():
    deadlines(g.user['id'])
    return dict(unread=unread_count())


@bp.post('/notifications/read-all')
@login_required
def read_all():
    get_db().execute('UPDATE notifications SET read_at=%s WHERE user_id=%s AND read_at IS NULL AND deleted_at IS NULL', (now(), g.user['id']))
    return redirect('/notifications')


@bp.post('/notifications/<int:notification_id>/open')
@login_required
def open_notification(notification_id):
    db = get_db()
    item = db.execute('SELECT target_url FROM notifications WHERE id=%s AND user_id=%s AND deleted_at IS NULL', (notification_id, g.user['id'])).fetchone()
    if not item:
        abort(404, '通知不存在。')
    db.execute('UPDATE notifications SET read_at=COALESCE(read_at,%s) WHERE id=%s AND user_id=%s', (now(), notification_id, g.user['id']))
    return redirect(item['target_url'])


@bp.post('/notifications/<int:notification_id>/delete')
@login_required
def delete(notification_id):
    try:
        number = max(1, int(request.form.get('page', '1')))
    except ValueError:
        abort(400, '页码无效。')
    # Preserve the event key so a deleted automatic reminder cannot be recreated.
    updated = get_db().execute('''UPDATE notifications SET deleted_at=%s
        WHERE id=%s AND user_id=%s AND deleted_at IS NULL''', (now(), notification_id, g.user['id']))
    if not updated.rowcount:
        abort(404, '通知不存在。')
    return redirect('/notifications' if number == 1 else f'/notifications?page={number}')
