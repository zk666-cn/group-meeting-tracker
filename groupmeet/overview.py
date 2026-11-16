"""Aggregate teacher overview; no student research titles or private payloads."""
from . import now
from .db import get_db


def teacher_summary():
    db = get_db()
    members = {key: 0 for key in ('teachers','doctoral','masters','undergraduates')}
    for row in db.execute("SELECT role,study_level,COUNT(*) n FROM users WHERE account_status='active' GROUP BY role,study_level"):
        key = 'teachers' if row['role']=='teacher' else {'博士':'doctoral','硕士':'masters','本科生':'undergraduates'}.get(row['study_level'])
        if key: members[key] += row['n']
    pending_leaves = db.execute("""SELECT COUNT(*) FROM leaves l JOIN meetings m ON m.id=l.meeting_id
        WHERE l.status='pending' AND l.schedule_revision=m.schedule_revision AND m.status IN ('published','ended')""").fetchone()[0]
    missing = db.execute("""SELECT COUNT(*) FROM invitations i JOIN meetings m ON m.id=i.meeting_id
        LEFT JOIN reports r ON r.meeting_id=i.meeting_id AND r.author_id=i.user_id
        WHERE m.status='published' AND i.reporter=1 AND (r.id IS NULL OR
        (i.ppt_required=1 AND NOT EXISTS(SELECT 1 FROM attachments a WHERE a.report_id=r.id)))""").fetchone()[0]
    research = {r['status']:r['n'] for r in db.execute("""SELECT x.status,COUNT(*) n FROM student_research x
        JOIN users u ON u.id=x.student_id WHERE u.account_status='active' AND x.kind='paper' GROUP BY x.status""")}
    return dict(members=members,total_members=sum(members.values()),pending_leaves=pending_leaves,
                missing_materials=missing,papers=dict(published=research.get('published',0),submitted=research.get('submitted',0),writing=research.get('writing',0)),
                meetings={r['status']:r['n'] for r in db.execute('SELECT status,COUNT(*) n FROM meetings GROUP BY status')})
