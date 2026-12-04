"""Ordered talks and explicit acknowledgements for one meeting."""
import json
from flask import Blueprint, abort, flash, g, redirect, request
from . import now
from .auth import login_required
from .db import get_db, transaction
from .notifications import meeting_event, send
from .services import can_manage_meeting, get_meeting, required_text

bp = Blueprint('agenda', __name__)


def read(meeting_id):
    row = get_db().execute('SELECT * FROM meeting_agendas WHERE meeting_id=%s', (meeting_id,)).fetchone()
    if row:
        return row['version'], json.loads(row['entries_json']), json.loads(row['acknowledgements_json'])
    entries = [{'user_id': p['user_id'], 'ppt': bool(p['ppt_required'])} for p in get_db().execute(
        'SELECT user_id,ppt_required FROM invitations WHERE meeting_id=%s AND reporter=1 ORDER BY user_id', (meeting_id,))]
    return 0, entries, {}


def write(db, meeting_id, version, entries, acknowledgements):
    db.execute('''INSERT INTO meeting_agendas(meeting_id,version,entries_json,acknowledgements_json)
        VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE version=VALUES(version),
        entries_json=VALUES(entries_json),acknowledgements_json=VALUES(acknowledgements_json)''',
        (meeting_id, version, json.dumps(entries), json.dumps(acknowledgements)))


def remind(db, meeting, version, reporters):
    send(db, reporters, f'meeting:{meeting["id"]}:agenda:{version}', '请确认组会汇报安排',
         f'《{meeting["title"]}》已安排你汇报，请打开组会详情确认收到。', f'/meetings/{meeting["id"]}')


def publish(db, meeting_id, entries=None):
    version, current, _ = read(meeting_id)
    entries = current if entries is None else entries
    write(db, meeting_id, version + 1, entries, {})
    remind(db, get_meeting(meeting_id), version + 1, [p['user_id'] for p in entries if p['user_id']])


def context(meeting, can_manage, people):
    if not can_manage and not any(p['user_id'] == g.user['id'] for p in people):
        return None
    version, entries, acknowledged = read(meeting['id'])
    approved = {r['user_id'] for r in get_db().execute(
        "SELECT user_id FROM leaves WHERE meeting_id=%s AND schedule_revision=%s AND status='approved'",
        (meeting['id'], meeting['schedule_revision']))}
    names = {p['user_id']: p['name'] for p in people}
    return dict(version=version, editable=can_manage and meeting['phase']=='before',
                can_ack=meeting['phase']=='before' and any(e['user_id']==g.user['id'] for e in entries)
                        and str(g.user['id']) not in acknowledged and g.user['id'] not in approved,
                candidates=[dict(user_id=p['user_id'], name=p['name'], excused=p['user_id'] in approved)
                            for p in people if p['role']=='student' and p['account_status']=='active'] if can_manage else [],
                entries=[dict(p, name=names.get(p['user_id'], '轮空'), excused=p['user_id'] in approved,
                              acknowledged=acknowledged.get(str(p['user_id'])) if can_manage or p['user_id']==g.user['id'] else None)
                         for p in entries])


@bp.post('/meetings/<int:meeting_id>/agenda/ack')
@login_required
def acknowledge(meeting_id):
    with transaction(('meetings', meeting_id)) as db:
        meeting = get_meeting(meeting_id)
        version, entries, acknowledged = read(meeting_id)
        if not any(e['user_id'] == g.user['id'] for e in entries):
            abort(403, '仅本场汇报人可以确认。')
        if meeting['phase'] != 'before' or request.form.get('version') != str(version):
            abort(409, '汇报安排已调整或会议已开始，请刷新页面。')
        if g.user['account_status'] != 'active' or db.execute(
            "SELECT 1 FROM leaves WHERE meeting_id=%s AND schedule_revision=%s AND user_id=%s AND status='approved'",
            (meeting_id, meeting['schedule_revision'], g.user['id'])).fetchone():
            abort(409, '当前不能确认本场汇报。')
        acknowledged.setdefault(str(g.user['id']), now())
        write(db, meeting_id, version, entries, acknowledged)
        db.execute('UPDATE notifications SET read_at=COALESCE(read_at,%s) WHERE user_id=%s AND event_key=%s',
                   (now(),g.user['id'],f'meeting:{meeting_id}:agenda:{version}'))
    flash('已确认收到汇报安排。', 'success')
    return redirect(f'/meetings/{meeting_id}')


@bp.post('/meetings/<int:meeting_id>/agenda')
@login_required
def update(meeting_id):
    reason = required_text('reason', '调整原因', 2000)
    try:
        items = json.loads(request.form.get('entries', ''))
        if not isinstance(items, list) or len(items)>200:
            raise ValueError
        entries = [dict(user_id=e['user_id'], ppt=e['ppt']) for e in items]
        ids = [e['user_id'] for e in entries if e['user_id'] is not None]
        if any(type(i) is not int for i in ids) or len(ids)!=len(set(ids)) or any(type(e['ppt']) is not bool for e in entries):
            raise ValueError
        for e in entries:
            if e['user_id'] is None:
                e['ppt'] = False
    except (ValueError, TypeError, KeyError):
        abort(400, '请选择有效且不重复的汇报人，轮空可留空。')
    from .affairs import dump, revision
    from .meeting_rules import schedule_transaction
    with schedule_transaction(meeting_id) as db:
        meeting = get_meeting(meeting_id)
        if not can_manage_meeting(g.user['id'], meeting_id):
            abort(403, '只有本场负责人或教师可以调整议程。')
        revision(meeting)
        version, old, acknowledgements = read(meeting_id)
        if meeting['phase'] != 'before' or request.form.get('version') != str(version):
            abort(409, '议程已更新或会议已开始，请刷新。')
        choices = {r['user_id'] for r in db.execute("""SELECT i.user_id FROM invitations i JOIN users u ON u.id=i.user_id
            WHERE i.meeting_id=%s AND u.role='student' AND u.account_status='active'
            AND NOT EXISTS (SELECT 1 FROM leaves l WHERE l.meeting_id=i.meeting_id AND l.user_id=i.user_id
                AND l.schedule_revision=%s AND l.status='approved')""", (meeting_id, meeting['schedule_revision']))}
        if not set(ids)<=choices:
            abort(400, '汇报人必须是本场在组且未获准请假的受邀学生。')
        if entries != old:
            old_slots = {e['user_id']: (i,e['ppt']) for i,e in enumerate(old) if e['user_id']}
            new_slots = {e['user_id']: (i,e['ppt']) for i,e in enumerate(entries) if e['user_id']}
            kept = {str(uid): acknowledgements[str(uid)] for uid in new_slots
                    if old_slots.get(uid)==new_slots[uid] and str(uid) in acknowledgements}
            version += 1
            write(db, meeting_id, version, entries, kept)
            db.execute('UPDATE invitations SET reporter=0,ppt_required=0 WHERE meeting_id=%s', (meeting_id,))
            for e in entries:
                if e['user_id']:
                    db.execute('UPDATE invitations SET reporter=1,ppt_required=%s WHERE meeting_id=%s AND user_id=%s',
                               (int(e['ppt']), meeting_id, e['user_id']))
            db.execute("""INSERT INTO meeting_audit(meeting_id,kind,old_json,new_json,reason,operator_id,created_at)
                VALUES (%s,'agenda',%s,%s,%s,%s,%s)""",
                (meeting_id, dump({'entries':old}), dump({'entries':entries}), reason, g.user['id'], now()))
            if meeting['weekly_template_id']:
                from .weekly import defer_reporters
                approved={r['user_id'] for r in db.execute(
                    "SELECT user_id FROM leaves WHERE meeting_id=%s AND schedule_revision=%s AND status='approved'",
                    (meeting_id,meeting['schedule_revision']))}
                defer_reporters(db, meeting['weekly_template_id'], (set(old_slots)-set(new_slots)) & approved)
            meeting_event(db, meeting_id, f'agenda-update:{version}', '组会议程已调整',
                          f'《{meeting["title"]}》的汇报顺序有变化，请查看最新议程。')
            send(db, [meeting['organizer_id']], f'meeting:{meeting_id}:agenda-update:{version}',
                 '组会议程已调整', f'《{meeting["title"]}》的议程已更新。', f'/meetings/{meeting_id}')
            remind(db, meeting, version, [uid for uid in new_slots if old_slots.get(uid)!=new_slots[uid]])
            send(db, set(old_slots)-set(new_slots), f'meeting:{meeting_id}:agenda-removed:{version}',
                 '本场汇报安排已取消', f'《{meeting["title"]}》本场暂不安排你汇报。', f'/meetings/{meeting_id}')
    flash('议程已更新。', 'success')
    return redirect(f'/meetings/{meeting_id}')
