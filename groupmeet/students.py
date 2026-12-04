"""Teacher-managed student accounts with CSV preview and retained history."""
import csv
import io
import re

from flask import Blueprint, abort, flash, g, jsonify, request, redirect
from werkzeug.security import generate_password_hash

from . import today
from .auth import login_required
from .db import get_db, transaction, pymysql
from .ui import page

bp = Blueprint('students', __name__)
LEVELS = {'本科生', '硕士', '博士'}
LEVEL_ALIASES = {'博':'博士', '硕':'硕士', '本':'本科生'}
INITIAL_PASSWORD = '123456'


def teacher():
    if g.user['role'] != 'teacher' or g.user['mentor_type'] != 'primary':
        abort(403, '只有大导师可以管理学生账号和学籍。')


def academic_year():
    date = today()
    return int(date[:4]) - int(date[5:7] < '09')


def year_name(number):
    digits = '零一二三四五六七八九'
    if number < 10:
        return digits[number]
    tens, ones = divmod(number, 10)
    return (digits[tens] if tens > 1 else '') + '十' + (digits[ones] if ones else '')


def grade_label(row):
    level='本科' if row['study_level']=='本科生' else row['study_level']
    return (f"{level}{year_name(academic_year()-row['entry_year']+1)}年级"
            if row['entry_year'] and level and row['entry_year']<=academic_year() else '待完善')


def validate_year_level(year, level):
    try:
        year = int(year)
    except (ValueError, TypeError):
        abort(400, '入学年份须为四位年份。')
    if year < 1970 or year > academic_year() + 1 or level not in LEVELS:
        abort(400, '请填写有效入学年份，培养层次为本科生、硕士或博士。')
    return year


def parse_file():
    upload = request.files.get('students')
    if not upload or not upload.filename.lower().endswith('.csv'):
        abort(400, '请上传 CSV 学生名单。')
    raw = upload.stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        abort(400, '名单文件不能超过1 MiB。')
    try:
        content = raw.decode('utf-8-sig')
    except UnicodeDecodeError:
        abort(400, '请将名单另存为 CSV UTF-8 格式。')
    try:
        reader = csv.DictReader(io.StringIO(content), strict=True)
        basic=['姓名','学号','入学年份','培养层次']
        extra=['学院','学位类型','专业','专业领域']
        extended=reader.fieldnames==basic+extra
        if reader.fieldnames!=basic and not extended:
            abort(400, '名单须为原四列表头，或在其后添加：学院、学位类型、专业、专业领域。')
        rows, seen = [], set()
        for number, row in enumerate(reader, 2):
            if len(rows) >= 500 or None in row or any(v is None for v in row.values()):
                abort(400, '名单最多500人，每行列数须与表头一致。')
            name, no, year, level = [row[k].strip() for k in basic]
            level = LEVEL_ALIASES.get(level, level)
            if not name or len(name) > 80 or not name.isprintable() or not re.fullmatch(r'[A-Za-z0-9_]{3,32}', no):
                abort(400, f'第{number}行姓名或学号无效，学号须为3—32位字母、数字或下划线。')
            if no in seen:
                abort(400, f'第{number}行学号重复，请先整理名单。')
            seen.add(no)
            from .academics import validate
            academic=validate(level,*(row[k] for k in extra)) if extended else validate(level)
            rows.append(dict(name=name, student_no=no, entry_year=validate_year_level(year, level), study_level=level,**academic))
    except csv.Error:
        abort(400, 'CSV格式无效，请重新保存名单。')
    if not rows:
        abort(400, '名单中没有学生。')
    return rows


def find_existing(no):
    return get_db().execute('SELECT id,role FROM users WHERE username=%s OR student_no=%s', (no, no)).fetchone()


@bp.get('/students')
@login_required
def index():
    teacher()
    rows = get_db().execute("""SELECT s.id,s.username,s.name,s.student_no,s.entry_year,s.study_level,s.account_status,s.master_organizer,s.college,s.degree_type,s.major,s.major_field,s.direction_id,d.name direction_name,
        a.mentor_id assistant_mentor_id,m.name assistant_mentor_name,m.role assistant_mentor_role,
        m.academic_title assistant_mentor_title FROM users s LEFT JOIN student_mentors a ON a.student_id=s.id
        LEFT JOIN users m ON m.id=a.mentor_id LEFT JOIN research_directions d ON d.id=s.direction_id WHERE s.role='student' ORDER BY s.account_status,s.entry_year DESC,s.id""").fetchall()
    for row in rows:
        row['grade']=grade_label(row)
    totals = {r['student_id']: r for r in get_db().execute("""SELECT student_id,
        SUM(kind='paper' AND status='published') published,
        SUM(kind='paper' AND status='submitted') submitted,
        SUM(kind='paper' AND status='writing') writing,
        SUM(kind='patent') patent FROM student_research GROUP BY student_id""")}
    for row in rows:
        row['research_summary'] = {k:int(totals.get(row['id'], {}).get(k,0)) for k in ('published','submitted','writing','patent')}
    from .mentorship import candidates
    from .directions import choices
    from .academics import catalog
    return page('students.html', students=rows,mentor_candidates=candidates(),directions=choices(),academic_catalog=catalog())


@bp.post('/students/preview')
@login_required
def preview():
    teacher()
    rows = parse_file()
    for row in rows:
        row['existing'] = bool(find_existing(row['student_no']))
    return jsonify(rows=rows, new_count=sum(not row['existing'] for row in rows))


@bp.post('/students/import')
@login_required
def import_students():
    teacher()
    rows, credentials, skipped = parse_file(), [], []
    try:
        with transaction() as db:
            from .registration import settings
            settings(lock=True)
            for row in rows:
                if find_existing(row['student_no']):
                    skipped.append(row['student_no'])
                    continue
                password = INITIAL_PASSWORD
                db.execute('''INSERT INTO users (username,name,password_hash,role,is_organizer,student_no,entry_year,study_level,college,degree_type,major,major_field)
                    VALUES (%s,%s,%s,'student',0,%s,%s,%s,%s,%s,%s,%s)''',
                    (row['student_no'], row['name'], generate_password_hash(password), row['student_no'], row['entry_year'], row['study_level'],row['college'],row['degree_type'],row['major'],row['major_field']))
                credentials.append(dict(name=row['name'], username=row['student_no'], password=password))
    except pymysql.IntegrityError:
        abort(409, '名单中的账号刚被创建，本次导入已回滚，请重新预览。')
    response = jsonify(credentials=credentials, skipped=skipped)
    response.headers['Cache-Control'] = 'no-store'
    return response


@bp.post('/students/<int:student_id>/manage')
@login_required
def manage(student_id):
    teacher()
    action = request.form.get('action')
    with transaction() as db:
        from .registration import settings
        settings(lock=True)
        row = db.execute("SELECT * FROM users WHERE id=%s AND role='student' FOR UPDATE", (student_id,)).fetchone()
        if not row:
            abort(404, '学生不存在。')
        if action in {'grant_master_organizer','revoke_master_organizer'}:
            if row['account_status'] != 'active' or row['study_level'] != '硕士':
                abort(409, '只有在组硕士可以设置组会组织权限。')
            enabled=action=='grant_master_organizer'
            db.execute('UPDATE users SET master_organizer=%s WHERE id=%s',(int(enabled),student_id))
            if not enabled:
                from .affairs import transfer_open_meetings
                transfer_open_meetings(db,student_id,g.user['id'],'大导师撤销硕士组织授权')
        elif action == 'profile':
            from .directions import assign_person
            assign_person(db,row,request.form.get('direction_id'))
            level = request.form.get('study_level', '')
            level = LEVEL_ALIASES.get(level, level)
            year = validate_year_level(request.form.get('entry_year'), level)
            from .academics import validate
            changed_level=level!=row['study_level']
            keys=('college','degree_type','major','major_field')
            academic=validate(level,*(request.form.get(k, ('' if changed_level and k!='college' else row.get(k)) or '') for k in keys))
            db.execute('UPDATE users SET college=%s,degree_type=%s,major=%s,major_field=%s WHERE id=%s',(*[academic[k] for k in keys],student_id))
            from .mentorship import assign
            assign(db,row,level,request.form.get('assistant_mentor_id'))
            if level!='博士':
                db.execute('DELETE FROM student_mentors WHERE mentor_id=%s', (student_id,))
            db.execute('UPDATE users SET entry_year=%s,study_level=%s WHERE id=%s', (year, level, student_id))
        elif action=='suspend':
            if row['account_status']!='active':abort(409,'仅在组学生可以办理休学。')
            db.execute("UPDATE users SET account_status='suspended' WHERE id=%s",(student_id,))
        elif action=='resume':
            if row['account_status']!='suspended':abort(409,'仅休学学生可以复学。')
            db.execute("UPDATE users SET account_status='active' WHERE id=%s",(student_id,))
        elif action in {'graduated', 'withdrawn'}:
            db.execute('DELETE FROM student_mentors WHERE student_id=%s OR mentor_id=%s',(student_id,student_id))
            db.execute('UPDATE users SET account_status=%s,is_organizer=0 WHERE id=%s', (action, student_id))
        elif action == 'reset' and row['account_status'] == 'active':
            password = INITIAL_PASSWORD
            db.execute('UPDATE users SET password_hash=%s,auth_version=auth_version+1 WHERE id=%s', (generate_password_hash(password), student_id))
            response = jsonify(credentials=[dict(name=row['name'], username=row['username'], password=password)], skipped=[])
            response.headers['Cache-Control'] = 'no-store'
            return response
        else:
            abort(400, '不支持的学生管理操作。')
        if row['master_organizer'] and (action in {'suspend','graduated','withdrawn'} or action=='profile' and level!='硕士'):
            db.execute('UPDATE users SET master_organizer=0 WHERE id=%s',(student_id,))
            from .affairs import transfer_open_meetings
            transfer_open_meetings(db,student_id,g.user['id'],'硕士学籍变化，组织权限失效')
    if action in {'grant_master_organizer','revoke_master_organizer'}:
        flash('组会组织权限已更新。','success')
        return redirect('/students')
    flash('已办理休学；历史资料保留，新组会不再默认纳入。' if action=='suspend' else '已办理复学，可重新纳入组会。' if action=='resume' else '学生信息已更新。' if action == 'profile' else '学生已移出在组名单，账号已停用，历史资料保留。', 'success')
    return redirect('/students')
