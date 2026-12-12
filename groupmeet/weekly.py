"""Fixed weekly publication. Each due occurrence is checked under the publication lock."""
from contextlib import contextmanager, nullcontext
from datetime import datetime, timedelta
import json
from threading import Event, Thread

from flask import Blueprint, abort, flash, g, redirect, request
from . import now
from .auth import login_required
from .db import get_db
from .meeting_rules import overlapping, schedule_transaction
from .mentorship import can_organize
from .notifications import meeting_event, send
from .busy import overlaps

bp = Blueprint('weekly', __name__)


def context():
    return get_db().execute('''SELECT w.id,w.title,w.location,w.next_date,w.last_error,w.enabled,u.name owner_name
        FROM weekly_templates w JOIN users u ON u.id=w.owner_id
        WHERE %s OR w.owner_id=%s ORDER BY w.id DESC''', (g.user['role']=='teacher', g.user['id'])).fetchall()


def save(db, title, location, start, end, grouping, invited, required, reporters, ppt, recorder_id, guests):
    try:
        lead = int(request.form.get('lead_hours', '48'))
        slots = int(request.form.get('talk_count', '1'))
        if not 1 <= lead <= 168 or not 1 <= slots <= 20:
            raise ValueError
    except ValueError:
        abort(400, '提前发布须为1至168小时，每场轮值汇报人数须为1至20。')
    if start <= datetime.fromisoformat(now()):
        abort(400, '固定周会首场必须在未来。')
    if g.user['id'] not in invited:
        abort(400, '固定周会的负责人须在参会名单中。')
    queue = sorted(reporters)
    if not queue or slots > len(queue):
        abort(400, '请选择轮值学生，人数须达到每场汇报名额。')
    config = dict(grouping=grouping, invited=sorted(invited), required=sorted(required), queue=queue,
                  deferred=[], ppt=sorted(ppt), guests=guests, recorder_id=recorder_id, slots=slots,
                  start=start.time().isoformat(), end=end.time().isoformat(), lead=lead)
    return db.execute('INSERT INTO weekly_templates(owner_id,title,location,config_json,next_date) VALUES (%s,%s,%s,%s,%s)',
                      (g.user['id'], title, location, json.dumps(config, ensure_ascii=False), start.date())).lastrowid


def defer_reporters(db, template_id, ids):
    if not ids:
        return
    row = db.execute('SELECT config_json FROM weekly_templates WHERE id=%s FOR UPDATE', (template_id,)).fetchone()
    if not row:
        return
    config = json.loads(row['config_json'])
    config['deferred'] = list(dict.fromkeys(config['deferred']+sorted(ids & set(config['queue']))))
    db.execute('UPDATE weekly_templates SET config_json=%s WHERE id=%s', (json.dumps(config, ensure_ascii=False), template_id))


@bp.post('/weekly/<int:template_id>/status')
@login_required
def status(template_id):
    with schedule_transaction() as db:
        row = db.execute('SELECT * FROM weekly_templates WHERE id=%s FOR UPDATE', (template_id,)).fetchone()
        if not row:
            abort(404, '固定周会不存在。')
        if g.user['role']!='teacher' and (g.user['id']!=row['owner_id'] or not can_organize(g.user)):
            abort(403, '只有教师或本模板负责人可以调整。')
        action = request.form.get('action')
        if action not in {'pause','resume'}:
            abort(400, '请选择暂停或恢复。')
        owner = db.execute('SELECT * FROM users WHERE id=%s', (row['owner_id'],)).fetchone()
        if action=='resume' and not can_organize(owner):
            abort(409, '模板负责人已无组织权限。请由教师重新建立模板。')
        db.execute('UPDATE weekly_templates SET enabled=%s,last_error=%s WHERE id=%s',
                   (int(action=='resume'), '', template_id))
    flash('固定周会已暂停。' if action=='pause' else '固定周会已恢复检查。', 'success')
    return redirect('/meetings')


def _hold(db, template, message):
    if template['last_error'] == message:
        return
    db.execute('UPDATE weekly_templates SET last_error=%s WHERE id=%s', (message, template['id']))
    send(db, [template['owner_id']], f'weekly:{template["id"]}:{template["next_date"]}:blocked',
         '固定周会暂未发布', f'{template["title"]}：{message}', '/meetings')


def publish_due(stamp=None):
    current = datetime.fromisoformat(stamp or now())
    ids = [r['id'] for r in get_db().execute("SELECT id FROM weekly_templates WHERE enabled=1 AND next_date<=%s",
                                            ((current+timedelta(days=7)).date(),))]
    created = []
    for template_id in ids:
        with schedule_transaction() as db:
            template = db.execute('SELECT * FROM weekly_templates WHERE id=%s AND enabled=1 FOR UPDATE', (template_id,)).fetchone()
            if not template:
                continue
            config = json.loads(template['config_json'])
            start = datetime.fromisoformat(template['next_date']+'T'+config['start'])
            end = datetime.fromisoformat(template['next_date']+'T'+config['end'])
            if start <= current:
                # An offline or paused server does not publish meetings retroactively.
                weeks = (current-start).days//7+1
                start += timedelta(weeks=weeks)
                end += timedelta(weeks=weeks)
                template['next_date'] = start.date().isoformat()
                db.execute("UPDATE weekly_templates SET next_date=%s,last_error='' WHERE id=%s", (start.date(), template_id))
                template['last_error']=''
            if current < start-timedelta(hours=config['lead']):
                continue
            if db.execute('SELECT 1 FROM meetings WHERE weekly_template_id=%s AND occurrence_date=%s', (template_id, start.date())).fetchone():
                db.execute("UPDATE weekly_templates SET next_date=%s,last_error='' WHERE id=%s", (start.date()+timedelta(days=7),template_id))
                continue
            people = {u['id']:u for u in db.execute("SELECT * FROM users WHERE account_status='active'")}
            owner = people.get(template['owner_id'])
            if not owner or not can_organize(owner) or (owner['id'] not in config['invited'] and config['grouping']['meeting_type']!='all'):
                _hold(db, template, '负责人已无组会组织权限。')
                continue
            grouping = config['grouping']
            invited = set(people) if grouping['meeting_type']=='all' else set(config['invited']) & set(people)
            required = invited if grouping['meeting_type']=='all' else set(config['required']) & invited
            queue = [uid for uid in config['queue'] if uid in invited and people[uid]['role']=='student']
            priority = list(dict.fromkeys([uid for uid in config['deferred'] if uid in queue]+queue))
            chosen = priority[:config['slots']]
            if len(chosen) < config['slots']:
                _hold(db, template, '轮值名单中的在组学生不足，请调整模板。')
                continue
            periods = db.execute('SELECT * FROM busy_periods WHERE start_at<%s AND end_at>=%s',
                                 ((start.date()+timedelta(days=1)).isoformat(),start.date().isoformat()))
            blocks = [p for p in periods if p['user_id'] in required and overlaps(p,start,end)]
            hard = [p for p in overlapping(invited, required, start.isoformat(), end.isoformat()) if p['hard']]
            if blocks or hard:
                names = sorted({people[p['user_id']]['name'] for p in blocks+hard})
                _hold(db, template, '必到人员时间冲突：'+'、'.join(names)[:460])
                continue
            recorder = people.get(config['recorder_id'])
            from .recording import eligible
            recorder_id = recorder['id'] if eligible(recorder) and recorder['id'] in invited else None
            mid = db.execute("""INSERT INTO meetings(title,location,organizer_id,publisher_id,recorder_id,status,start_at,end_at,created_at,
                direction_id,meeting_type,direction_ids_json,weekly_template_id,occurrence_date)
                VALUES (%s,%s,%s,%s,%s,'published',%s,%s,%s,%s,%s,%s,%s,%s)""",
                (template['title'],template['location'],owner['id'],owner['id'],recorder_id,start.isoformat(),end.isoformat(),
                 current.isoformat(),grouping['direction_id'],grouping['meeting_type'],grouping['direction_ids_json'],
                 template_id,start.date())).lastrowid
            ppt = set(config['ppt'])
            db.executemany('INSERT INTO invitations(meeting_id,user_id,required,reporter,ppt_required) VALUES (%s,%s,%s,%s,%s)',
               [(mid,uid,int(uid in required),int(uid in chosen),int(uid in chosen and uid in ppt)) for uid in sorted(invited)])
            if config['guests']:
                db.executemany('INSERT INTO meeting_guests(meeting_id,name,affiliation) VALUES (%s,%s,%s)',
                               [(mid,name,affiliation) for name,affiliation in config['guests']])
            from .agenda import publish
            publish(db,mid,[dict(user_id=uid,ppt=uid in ppt) for uid in chosen])
            meeting_event(db,mid,'published','组会已发布',f'{template["title"]}，{start:%Y-%m-%d %H:%M}，{template["location"]}。')
            config['queue'] = [uid for uid in config['queue'] if uid not in chosen]+chosen
            config['deferred'] = [uid for uid in config['deferred'] if uid in queue and uid not in chosen]
            db.execute("UPDATE weekly_templates SET next_date=%s,config_json=%s,last_error='' WHERE id=%s",
                       (start.date()+timedelta(days=7),json.dumps(config,ensure_ascii=False),template_id))
            created.append(mid)
    return created


@contextmanager
def worker(app_provider, seconds=30, lock=None):
    stop = Event()
    def loop():
        while not stop.is_set():
            try:
                with lock if lock is not None else nullcontext():
                    app = app_provider()
                    with app.app_context():
                        publish_due()
            except Exception:
                app.logger.exception('固定周会发布检查失败。')
            stop.wait(seconds)
    runner = Thread(target=loop, name='weekly-publication', daemon=True)
    runner.start()
    try:
        yield
    finally:
        stop.set()
        runner.join(timeout=2)
