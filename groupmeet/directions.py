"""Stable research-direction membership, independent of historical meeting rosters."""
import json
from flask import Blueprint, abort, flash, g, redirect, request
from . import now
from .auth import login_required
from .db import get_db, transaction, pymysql
from .ui import page

bp=Blueprint('directions',__name__)


def choices():
    return get_db().execute('SELECT id,name,description FROM research_directions ORDER BY id').fetchall()


def selected(value):
    try: did=int(value) if value else None
    except (ValueError,TypeError): abort(400,'请选择有效的研究方向。')
    if did is not None and not get_db().execute('SELECT id FROM research_directions WHERE id=%s',(did,)).fetchone():
        abort(400,'研究方向不存在，请刷新后重试。')
    return did


def assign_person(db,person,supplied):
    if supplied is None:return
    did=selected(supplied)
    if person['role']=='teacher' and person['mentor_type']=='primary' and did is not None:
        abort(400,'大导师面向全组，不绑定研究方向。')
    db.execute('UPDATE users SET direction_id=%s WHERE id=%s',(did,person['id']))


def meeting_context():
    locations=[r['location'] for r in get_db().execute("SELECT location FROM meetings WHERE TRIM(location)<>'' GROUP BY location ORDER BY MAX(id) DESC LIMIT 12")]
    return dict(directions=choices(),default_direction_id=g.user.get('direction_id'),locations=locations)


def audience(invited,required,existing=None):
    existing=existing or {}
    did=selected(request.form.get('direction_id',existing.get('direction_id')))
    kind=request.form.get('meeting_type') or existing.get('meeting_type') or ('direction' if did else 'cross')
    if kind not in {'direction','all','cross'}:abort(400,'组会类型须为方向组会、全组大组会或跨方向组会。')
    if kind=='direction' and did is None:abort(400,'方向组会须选择研究方向。')
    if kind=='all':
        active={u['id'] for u in get_db().execute("SELECT id FROM users WHERE account_status='active'")}
        if set(invited)!=active or set(required)!=active:abort(400,'全组大组会须包含全部在组成员，并设为必到。')
        return dict(meeting_type=kind,direction_id=None,direction_ids_json='[]')
    ids=[did] if kind=='direction' else []
    if kind=='cross':
        for value in request.form.getlist('direction_ids'):
            item=selected(value)
            if item and item not in ids:ids.append(item)
        if not any(k in request.form for k in ('meeting_type','direction_ids','direction_id')):
            ids=list(existing.get('direction_ids',[]))
        if invited:
            for row in get_db().execute('SELECT DISTINCT direction_id FROM users WHERE id IN ('+','.join(['%s']*len(invited))+') AND direction_id IS NOT NULL',tuple(invited)):
                if row['direction_id'] not in ids:ids.append(row['direction_id'])
    return dict(meeting_type=kind,direction_id=did if kind=='direction' else None,direction_ids_json=json.dumps(sorted(ids)))


def grouped(row):
    row['meeting_type']=row.get('meeting_type') or ('direction' if row.get('direction_id') else 'cross')
    try:ids=json.loads(row.get('direction_ids_json') or '[]')
    except (ValueError,TypeError):ids=[]
    row['direction_ids']=ids if isinstance(ids,list) else []
    if row.get('direction_id') and row['direction_id'] not in row['direction_ids']:row['direction_ids'].append(row['direction_id'])
    return row


@bp.get('/directions')
@login_required
def index():
    rows=choices()
    members=get_db().execute("""SELECT id,name,role,mentor_type,academic_title,study_level,direction_id
        FROM users WHERE account_status='active' AND NOT(role='teacher' AND mentor_type='primary') ORDER BY role,id""").fetchall()
    for row in rows:row['member_ids']=[u['id'] for u in members if u['direction_id']==row['id']]
    return page('directions.html',directions=rows,members=members,can_manage=g.user['role']=='teacher' and g.user['mentor_type']=='primary')


@bp.post('/directions')
@bp.post('/directions/<int:direction_id>')
@login_required
def save(direction_id=None):
    if g.user['role']!='teacher' or g.user['mentor_type']!='primary':abort(403,'研究方向及成员由大导师维护。')
    name=request.form.get('name','').strip();description=request.form.get('description','').strip()
    if not name or len(name)>80 or not name.isprintable() or len(description)>2000:abort(400,'方向名称必填且最多80字，说明最多2000字。')
    try: member_ids={int(x) for x in request.form.getlist('members')}
    except ValueError:abort(400,'方向成员无效。')
    try:
        with transaction() as db:
            if direction_id and not db.execute('SELECT id FROM research_directions WHERE id=%s FOR UPDATE',(direction_id,)).fetchone():abort(404,'研究方向不存在。')
            valid={r['id'] for r in db.execute("SELECT id FROM users WHERE account_status='active' AND NOT(role='teacher' AND mentor_type='primary') FOR UPDATE")}
            if not member_ids<=valid:abort(400,'仅可选择在组小导师和学生，大导师不绑定方向。')
            if direction_id:db.execute('UPDATE research_directions SET name=%s,description=%s WHERE id=%s',(name,description,direction_id))
            else:direction_id=db.execute('INSERT INTO research_directions (name,description,created_at) VALUES (%s,%s,%s)',(name,description,now())).lastrowid
            db.execute("UPDATE users SET direction_id=NULL WHERE direction_id=%s AND account_status='active'",(direction_id,))
            for uid in member_ids:db.execute('UPDATE users SET direction_id=%s WHERE id=%s',(direction_id,uid))
    except pymysql.IntegrityError:abort(409,'研究方向名称已存在，请换一个名称。')
    flash('研究方向和成员已保存；已有组会的参会名单保持原记录。','success')
    return redirect('/directions')
