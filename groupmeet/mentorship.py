"""Optional assistant supervision for master's students, with scoped student access."""
from flask import Blueprint, abort, g

from . import now
from .auth import login_required
from .db import get_db
from .ui import page

bp = Blueprint('mentorship', __name__)
TITLES = {'教授', '副教授', '讲师'}
VALID = """s.role='student' AND s.study_level='硕士' AND s.account_status='active'
    AND m.account_status='active' AND ((m.role='teacher' AND m.mentor_type='assistant')
    OR (m.role='student' AND m.study_level='博士'))"""


def advisees(mentor_id):
    return get_db().execute(f'''SELECT s.id,s.name,s.username,s.student_no,s.entry_year,s.study_level
        FROM student_mentors a JOIN users s ON s.id=a.student_id JOIN users m ON m.id=a.mentor_id
        WHERE a.mentor_id=%s AND {VALID} ORDER BY s.student_no,s.id''', (mentor_id,)).fetchall()


def can_guide(mentor_id, student_id):
    return bool(get_db().execute(f'''SELECT 1 FROM student_mentors a
        JOIN users s ON s.id=a.student_id JOIN users m ON m.id=a.mentor_id
        WHERE a.mentor_id=%s AND a.student_id=%s AND {VALID}''', (mentor_id,student_id)).fetchone())


def is_student_mentor(user):
    return bool(user['role']=='student' and advisees(user['id']))


def with_roles(rows):
    ids={r['mentor_id'] for r in get_db().execute(f'''SELECT DISTINCT a.mentor_id
        FROM student_mentors a JOIN users s ON s.id=a.student_id JOIN users m ON m.id=a.mentor_id
        WHERE m.role='student' AND {VALID}''')}
    for row in rows:
        row['is_student_mentor']=(row.get('user_id',row.get('id')) in ids)
    return rows


def can_organize(user):
    return user.get('account_status','active')=='active' and (user['role']=='teacher' or (user['role']=='student' and (user.get('study_level')=='博士' or (user.get('study_level')=='硕士' and user.get('master_organizer')))))


def candidates():
    return get_db().execute("""SELECT id,name,role,mentor_type,academic_title,study_level FROM users
        WHERE account_status='active' AND ((role='teacher' AND mentor_type='assistant')
        OR (role='student' AND study_level='博士')) ORDER BY role,name,id""").fetchall()


def assign(db, student, level, supplied):
    old = db.execute('SELECT mentor_id FROM student_mentors WHERE student_id=%s', (student['id'],)).fetchone()
    if supplied is None:
        mentor_id = old['mentor_id'] if old and level=='硕士' else 0
    else:
        try:
            mentor_id = int(supplied or 0)
        except ValueError:
            abort(400, '请选择有效的小导师。')
    if mentor_id and (level!='硕士' or student['account_status']!='active'):
        if student['account_status']=='suspended' and level=='硕士' and old and mentor_id==old['mentor_id']:
            return
        abort(400, '仅在组硕士可设置小导师。')
    if mentor_id:
        mentor = db.execute("""SELECT id FROM users WHERE id=%s AND account_status='active'
            AND ((role='teacher' AND mentor_type='assistant') OR (role='student' AND study_level='博士'))
            FOR UPDATE""", (mentor_id,)).fetchone()
        if not mentor or mentor_id==student['id']:
            abort(400, '小导师须为在组教师小导师或博士生，不能选择本人。')
        db.execute('''INSERT INTO student_mentors (student_id,mentor_id,assigned_by,updated_at)
            VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE mentor_id=VALUES(mentor_id),
            assigned_by=VALUES(assigned_by),updated_at=VALUES(updated_at)''', (student['id'],mentor_id,g.user['id'],now()))
    else:
        db.execute('DELETE FROM student_mentors WHERE student_id=%s', (student['id'],))


@bp.get('/advisees')
@login_required
def index():
    if g.user['role']!='teacher' and not is_student_mentor(g.user):
        abort(403, '当前没有指导学生。')
    from .students import grade_label
    rows=advisees(g.user['id'])
    for row in rows:
        row['grade']=grade_label(row)
    return page('advisees.html',students=rows)


@bp.get('/mentors')
@login_required
def roster():
    if g.user['role']!='teacher':
        abort(403,'组内导师管理仅教师可查看。')
    rows=get_db().execute("""SELECT u.id,u.name,u.username,u.role,u.mentor_type,u.academic_title,u.study_level,u.college,u.direction_id,d.name direction_name,
        (SELECT COUNT(*) FROM student_mentors a JOIN users s ON s.id=a.student_id
         WHERE a.mentor_id=u.id AND s.account_status='active' AND s.study_level='硕士') advisee_count
        FROM users u LEFT JOIN research_directions d ON d.id=u.direction_id WHERE u.account_status='active' AND (u.role='teacher' OR
        (u.role='student' AND u.study_level='博士' AND EXISTS(SELECT 1 FROM student_mentors a
         JOIN users s ON s.id=a.student_id WHERE a.mentor_id=u.id AND s.account_status='active' AND s.study_level='硕士')))
        ORDER BY CASE WHEN u.role='teacher' AND u.mentor_type='primary' THEN 0
        WHEN u.role='teacher' THEN 1 ELSE 2 END,u.name,u.id""").fetchall()
    for row in rows:row['is_student_mentor']=row['role']=='student'
    return page('mentor_roster.html',mentors=rows,can_invite=g.user['mentor_type']=='primary',
                assistant_count=sum(r['role']=='student' or r['mentor_type']=='assistant' for r in rows))


@bp.get('/mentors/<int:mentor_id>')
@login_required
def mentor_students(mentor_id):
    if g.user['role']!='teacher' or (g.user['mentor_type']!='primary' and mentor_id!=g.user['id']):abort(403,'仅大导师可查看全组指导名单，小导师只能查看本人所带学生。')
    mentor=get_db().execute("SELECT id,name,role,mentor_type,academic_title,study_level FROM users WHERE id=%s AND account_status='active'",(mentor_id,)).fetchone()
    if not mentor or (mentor['role']!='teacher' and not is_student_mentor(mentor)):
        abort(404,'找不到在组小导师。')
    from .students import grade_label
    rows=advisees(mentor_id)
    for row in rows:row['grade']=grade_label(row)
    return page('advisees.html',students=rows,mentor=mentor)
