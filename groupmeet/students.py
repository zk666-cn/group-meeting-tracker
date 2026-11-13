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
    if g.user['role'] != 'teacher':
        abort(403, '只有导师可以管理学生账号。')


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
        if reader.fieldnames != ['姓名', '学号', '入学年份', '培养层次']:
            abort(400, '名单表头须依次为：姓名、学号、入学年份、培养层次。')
        rows, seen = [], set()
        for number, row in enumerate(reader, 2):
            if len(rows) >= 500 or None in row or any(v is None for v in row.values()):
                abort(400, '名单最多500人，每行必须完整填写四列。')
            name, no, year, level = [row[k].strip() for k in reader.fieldnames]
            level = LEVEL_ALIASES.get(level, level)
            if not name or len(name) > 80 or not name.isprintable() or not re.fullmatch(r'[A-Za-z0-9_]{3,32}', no):
                abort(400, f'第{number}行姓名或学号无效，学号须为3—32位字母、数字或下划线。')
            if no in seen:
                abort(400, f'第{number}行学号重复，请先整理名单。')
            seen.add(no)
            rows.append(dict(name=name, student_no=no, entry_year=validate_year_level(year, level), study_level=level))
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
    rows = get_db().execute("""SELECT s.id,s.username,s.name,s.student_no,s.entry_year,s.study_level,s.account_status,s.is_organizer,
        a.mentor_id assistant_mentor_id,m.name assistant_mentor_name,m.role assistant_mentor_role,
        m.academic_title assistant_mentor_title FROM users s LEFT JOIN student_mentors a ON a.student_id=s.id
        LEFT JOIN users m ON m.id=a.mentor_id WHERE s.role='student' ORDER BY s.account_status,s.entry_year DESC,s.id""").fetchall()
    for row in rows:
        row['grade']=grade_label(row)
    from .mentorship import candidates
    return page('students.html', students=rows,mentor_candidates=candidates())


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
            for row in rows:
                if find_existing(row['student_no']):
                    skipped.append(row['student_no'])
                    continue
                password = INITIAL_PASSWORD
                db.execute('''INSERT INTO users (username,name,password_hash,role,is_organizer,student_no,entry_year,study_level)
                    VALUES (%s,%s,%s,'student',0,%s,%s,%s)''',
                    (row['student_no'], row['name'], generate_password_hash(password), row['student_no'], row['entry_year'], row['study_level']))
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
        if action == 'profile':
            level = request.form.get('study_level', '')
            level = LEVEL_ALIASES.get(level, level)
            year = validate_year_level(request.form.get('entry_year'), level)
            from .mentorship import assign
            assign(db,row,level,request.form.get('assistant_mentor_id'))
            if level!='博士':
                db.execute('DELETE FROM student_mentors WHERE mentor_id=%s', (student_id,))
            db.execute('UPDATE users SET entry_year=%s,study_level=%s WHERE id=%s', (year, level, student_id))
        elif action in {'grant_organizer', 'revoke_organizer'}:
            if row['account_status'] != 'active':
                abort(409, '只能为在组学生设置组织权限。')
            db.execute('UPDATE users SET is_organizer=%s WHERE id=%s', (int(action == 'grant_organizer'), student_id))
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
    flash('组织权限已更新。' if action in {'grant_organizer', 'revoke_organizer'} else '学生信息已更新。' if action == 'profile' else '学生已移出在组名单，账号已停用，历史资料保留。', 'success')
    return redirect('/students')
