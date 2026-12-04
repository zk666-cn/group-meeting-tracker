from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

from . import now
from .db import transaction


def seed_demo():
    stamp = now()
    base = datetime.fromisoformat(stamp)
    with transaction() as db:
        for username, name, role, organizer in (
            ('teacher', '陈老师', 'teacher', 0),
            ('organizer', '林同学', 'student', 0),
            ('student', '周同学', 'student', 0),
        ):
            db.execute('INSERT INTO users(username,name,password_hash,role,is_organizer,study_level,entry_year,college) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)',
                       (username, name, generate_password_hash('Demo12345!'), role, organizer,('博士' if username=='organizer' else '硕士') if role=='student' else None,base.year-int(base.month<9) if role=='student' else None,'计算机科学与技术学院' if role=='teacher' else None))
        for title, start, status in (
            ('第 07 次组会 · 阶段进展回顾', base - timedelta(days=7), 'archived'),
            ('第 08 次组会 · 实验结果讨论', base + timedelta(days=2), 'published'),
        ):
            mid = db.execute('''INSERT INTO meetings(title,location,organizer_id,recorder_id,status,start_at,end_at,created_at)
                VALUES (%s,%s,%s,2,%s,%s,%s,%s)''', (title, '科研楼 302 讨论室', 2, status,
                start.replace(hour=15, minute=0, second=0).isoformat(),
                start.replace(hour=16, minute=0, second=0).isoformat(), stamp)).lastrowid
            db.executemany('INSERT INTO invitations VALUES (%s,%s,%s,%s,%s)',
                           [(mid, 1, 1, 0, 0), (mid, 2, 0, 0, 0), (mid, 3, 1, 1, 1)])
        rid = db.execute('''INSERT INTO reports(meeting_id,author_id,title,abstract,progress,problems,next_plan,
            shared,created_at,updated_at) VALUES (1,3,%s,%s,%s,%s,%s,0,%s,%s)''',
            ('基线模型与对照实验进展', '完成首轮实验，汇总差异与待解决问题。',
             '完成数据预处理和基线模型训练，已整理实验记录。', '对照组样本量仍需补充。',
             '补齐对照实验，并整理数据说明。', stamp, stamp)).lastrowid
        cid = db.execute('INSERT INTO comments(report_id,teacher_id,body,after_archive,created_at) VALUES (%s,1,%s,0,%s)',
                         (rid, '补一组对照实验，记录参数和结果，下一次组会一起回查。', stamp)).lastrowid
        task_id = db.execute('''INSERT INTO tasks(comment_id,owner_id,title,requirement,due_date,status,created_at)
            VALUES (%s,3,%s,%s,%s,'review',%s)''', (cid, '补一组对照实验', '提交参数、结果对比及结论。',
            (base + timedelta(days=3)).date().isoformat(), stamp)).lastrowid
        db.execute("INSERT INTO task_updates(task_id,author_id,kind,body,created_at) VALUES (%s,3,'start',%s,%s)",
                   (task_id, '已开始补充对照实验。', stamp))
        db.execute("INSERT INTO task_updates(task_id,author_id,kind,body,created_at) VALUES (%s,3,'submit',%s,%s)",
                   (task_id, '已补充第一组结果，请老师验收；可退回后重提。', stamp))
        db.execute('''INSERT INTO tasks(comment_id,owner_id,title,requirement,due_date,status,created_at)
            VALUES (%s,3,%s,%s,%s,'active',%s)''', (cid, '更新数据说明', '补充数据来源和处理步骤。',
            (base - timedelta(days=1)).date().isoformat(), stamp))
