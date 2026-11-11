import io
import re
import tempfile
import unittest
import zipfile
from uuid import uuid4
from pathlib import Path

from groupmeet import create_app
from groupmeet.db import connect, get_db, init_db, pymysql
from groupmeet.mysql_config import read_config
from groupmeet.seed import seed_demo
from groupmeet.services import can_manage_meeting, get_material_status, overdue


def pptx():
    """Small OOXML-shaped input for attachment validation tests, not a demo deck."""
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w') as archive:
        archive.writestr('[Content_Types].xml', '<Types/>')
        archive.writestr('ppt/presentation.xml', '<presentation/>')
    stream.seek(0)
    return stream


class MySQLWorkflowFixture(unittest.TestCase):
    def setUp(self):
        test_root = Path(__file__).resolve().parents[1] / 'artifacts' / 'test-temp'
        test_root.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=test_root)
        root = Path(self.temp.name)
        self.database_name = 'groupmeet_test_' + uuid4().hex[:16]
        self.admin = connect(read_config(admin=True))
        with self.admin.cursor() as cursor:
            cursor.execute(f'CREATE DATABASE `{self.database_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci')
        mysql = dict(read_config(admin=True), database=self.database_name)
        self.app = create_app({'TESTING': True, 'SECRET_KEY': 'test-only',
                               'MYSQL': mysql,
                               'UPLOAD_FOLDER': str(root / 'uploads')})
        self.ctx = self.app.app_context()
        self.ctx.push()
        init_db()
        seed_demo()
        self.client = self.app.test_client()

    def tearDown(self):
        self.ctx.pop()
        # Only the randomly named database created by this test may be dropped.
        assert re.fullmatch(r'groupmeet_test_[0-9a-f]{16}', self.database_name)
        with self.admin.cursor() as cursor:
            cursor.execute(f'DROP DATABASE `{self.database_name}`')
        self.admin.close()
        # Verify the cleanup target stays within the project test workspace.
        Path(self.temp.name).resolve().relative_to(Path(__file__).resolve().parents[1] / 'artifacts' / 'test-temp')
        self.temp.cleanup()

    def login(self, username):
        self.client.get('/login')
        return self.post('/login', username=username, password='Demo12345!')

    def post(self, path, **values):
        with self.client.session_transaction() as session:
            token = session.get('csrf_token')
            if not token:
                session['csrf_token'] = token = 'test-csrf'
        values['csrf_token'] = token
        return self.client.post(path, data=values)

    def check_download(self, attachment_id, status=200):
        response = self.client.get(f'/attachments/{attachment_id}/download')
        try:
            self.assertEqual(response.status_code, status)
            if status == 200:
                self.assertTrue(response.data)
                self.assertEqual(response.headers['Cache-Control'], 'private, no-store')
        finally:
            response.close()

    def create_past_meeting(self):
        response = self.post('/meetings/new', title='联调组会', location='302',
            start_at='2025-01-02T14:00', end_at='2025-01-02T15:00',
            invited=['1','2','3'], required=['1','3'], reporter=['3'], ppt_required=['3'], confirmed='yes')
        self.assertEqual(response.status_code, 302)
        return get_db().execute('SELECT MAX(id) FROM meetings').fetchone()[0]

    def save_report(self, mid, shared=None):
        values = dict(title='实验进展', progress='完成对照实验', ppt=(pptx(), '实验.pptx'))
        if shared:
            values['shared'] = 'yes'
        response = self.post(f'/meetings/{mid}/report', **values)
        self.assertEqual(response.status_code, 302)
        return get_db().execute('SELECT id FROM reports WHERE meeting_id=%s AND author_id=3', (mid,)).fetchone()[0]

class WorkflowTests(MySQLWorkflowFixture):
    def test_complete_two_meeting_workflow_and_stale_reviews(self):
        self.login('organizer')
        mid = self.create_past_meeting()
        self.assertEqual(get_db().execute('SELECT schedule_source FROM meetings WHERE id=%s', (mid,)).fetchone()[0], 'manual')
        self.login('student')
        rid = self.save_report(mid)
        self.login('teacher')
        premature = self.post(f'/reports/{rid}/comments', body='提前点评')
        self.assertEqual(premature.status_code, 409)
        self.login('organizer')
        self.assertEqual(self.post(f'/meetings/{mid}/end').status_code, 302)
        self.login('teacher')
        self.assertEqual(self.post(f'/reports/{rid}/comments', body='需要补充对照实验', task_title='补充对照',
            requirement='提交参数与结果', due_date='2025-01-03').status_code, 302)
        tid = get_db().execute('SELECT MAX(id) FROM tasks').fetchone()[0]
        self.assertTrue(overdue(get_db().execute('SELECT * FROM tasks WHERE id=%s', (tid,)).fetchone()))
        self.login('student')
        self.assertEqual(self.post(f'/tasks/{tid}/updates', action='submit', body='跳过开始').status_code, 409)
        self.assertEqual(self.post(f'/tasks/{tid}/updates', action='start').status_code, 302)
        self.assertEqual(self.post(f'/tasks/{tid}/updates', action='progress', body='正在处理').status_code, 302)
        # Link a result to the student's report in the next scheduled meeting.
        next_rid = self.save_report(2)
        self.assertEqual(self.post(f'/tasks/{tid}/updates', action='submit', body='第一版结果',
            related_report_id=str(next_rid), attachment=(io.BytesIO(b'%PDF-1.4\nresult'), '结果.pdf')).status_code, 302)
        first = get_db().execute("SELECT MAX(id) FROM task_updates WHERE task_id=%s AND kind='submit'", (tid,)).fetchone()[0]
        self.login('teacher')
        self.assertEqual(self.post(f'/tasks/{tid}/review', decision='return', body='补充参数', submission_id=str(first)).status_code, 302)
        self.login('student')
        self.assertEqual(self.post(f'/tasks/{tid}/updates', action='submit', body='第二版结果').status_code, 302)
        second = get_db().execute("SELECT MAX(id) FROM task_updates WHERE task_id=%s AND kind='submit'", (tid,)).fetchone()[0]
        self.login('teacher')
        self.assertEqual(self.post(f'/tasks/{tid}/review', decision='approve', body='过期页面', submission_id=str(first)).status_code, 409)
        self.assertEqual(self.post(f'/tasks/{tid}/review', decision='approve', body='符合要求', submission_id=str(second)).status_code, 302)
        self.assertEqual(self.post(f'/tasks/{tid}/review', decision='approve', body='重复', submission_id=str(second)).status_code, 409)
        row = get_db().execute('SELECT * FROM tasks WHERE id=%s', (tid,)).fetchone()
        self.assertEqual(row['status'], 'done')
        self.assertFalse(overdue(row))
        history = self.client.get('/history?student=3').get_data(as_text=True)
        self.assertIn('实验进展', history)
        page = self.client.get(f'/tasks/{tid}').get_data(as_text=True)
        for text in ('第一版结果', '第二版结果', '补充参数', '符合要求', '结果.pdf', '后续汇报'):
            self.assertIn(text, page)
        self.assertEqual(get_db().execute('SELECT related_report_id FROM task_updates WHERE id=%s', (first,)).fetchone()[0], next_rid)

    def test_private_ppt_and_results_are_not_granted_by_organizer_role(self):
        self.login('student')
        rid = self.save_report(2)
        aid = get_db().execute('SELECT id FROM attachments WHERE report_id=%s', (rid,)).fetchone()[0]
        self.check_download(aid)
        self.login('organizer')
        self.assertTrue(can_manage_meeting(2,2))
        self.assertEqual(self.client.get('/meetings/2').status_code, 200)
        self.assertEqual(self.client.get(f'/reports/{rid}').status_code, 403)
        self.assertEqual(self.client.get(f'/attachments/{aid}/download').status_code, 403)
        self.assertEqual(self.client.get('/tasks/1').status_code, 403)
        self.assertNotIn('基线模型与对照实验进展', self.client.get('/history?student=3').get_data(as_text=True))
        self.login('teacher')
        self.check_download(aid)

    def test_ended_and_archived_material_lock_and_archive_supplement(self):
        self.login('student')
        original = dict(get_db().execute('SELECT * FROM reports WHERE id=1').fetchone())
        self.assertEqual(self.post('/meetings/1/report', title='篡改', progress='test', ppt=(pptx(), 'new.pptx')).status_code, 409)
        self.assertEqual(self.post('/reports/1/comments', body='越权').status_code, 403)
        self.login('teacher')
        self.assertEqual(self.post('/reports/1/comments', body='归档补充', task_title='归档后事项',
            requirement='补充数据', due_date='2027-01-01').status_code, 302)
        comment = get_db().execute('SELECT * FROM comments ORDER BY id DESC LIMIT 1').fetchone()
        self.assertEqual(comment['after_archive'], 1)
        self.assertEqual(dict(get_db().execute('SELECT * FROM reports WHERE id=1').fetchone()), original)
        self.assertEqual(get_db().execute('SELECT status FROM meetings WHERE id=1').fetchone()[0], 'archived')
        self.assertIn('归档后补充', self.client.get('/reports/1').get_data(as_text=True))
        # An ended meeting is locked as well; teacher cannot bypass the lock.
        get_db().execute("UPDATE meetings SET status='ended' WHERE id=2")
        get_db().commit()
        self.assertEqual(self.post('/meetings/2/report', title='越权补交', progress='test').status_code, 403)
        tid = get_db().execute('SELECT MAX(id) FROM tasks').fetchone()[0]
        self.login('student')
        self.assertEqual(self.post(f'/tasks/{tid}/updates', action='start').status_code, 302)
        self.assertEqual(self.post(f'/tasks/{tid}/updates', action='submit', body='归档后结果').status_code, 302)
        sid = get_db().execute("SELECT MAX(id) FROM task_updates WHERE task_id=%s AND kind='submit'", (tid,)).fetchone()[0]
        self.login('teacher')
        self.assertEqual(self.post(f'/tasks/{tid}/review', decision='approve', body='通过', submission_id=str(sid)).status_code, 302)

    def test_upload_rejections_leave_no_report_or_orphan_file(self):
        self.login('student')
        for filename, data in [('a.exe', b'test'), ('fake.pptx', b'not a zip'), ('empty.pptx', b'')]:
            self.assertEqual(self.post('/meetings/2/report', title='t', progress='p',
                ppt=(io.BytesIO(data), filename)).status_code, 400)
        self.app.config['MAX_ATTACHMENT_BYTES'] = 100
        self.assertEqual(self.post('/meetings/2/report', title='t', progress='p',
            ppt=(io.BytesIO(b'x'*101), 'large.pptx')).status_code, 413)
        self.assertFalse(get_db().execute('SELECT 1 FROM reports WHERE meeting_id=2').fetchone())
        self.assertEqual(list(Path(self.app.config['UPLOAD_FOLDER']).iterdir()), [])

    def test_attachment_replacement_and_sharing_preserve_private_comments(self):
        self.login('student')
        rid = self.save_report(2, shared=True)
        aid = get_db().execute('SELECT id FROM attachments WHERE report_id=%s', (rid,)).fetchone()[0]
        old_name = get_db().execute('SELECT stored_name FROM attachments WHERE id=%s', (aid,)).fetchone()[0]
        self.save_report(2, shared=True)
        self.assertFalse((Path(self.app.config['UPLOAD_FOLDER'])/old_name).exists())
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM attachments WHERE report_id=%s', (rid,)).fetchone()[0], 1)
        self.login('organizer')
        self.assertEqual(self.client.get(f'/reports/{rid}').status_code, 200)
        self.check_download(get_db().execute('SELECT id FROM attachments WHERE report_id=%s', (rid,)).fetchone()[0])
        get_db().execute("UPDATE reports SET shared=1 WHERE id=1")
        get_db().commit()
        self.assertNotIn('补一组对照实验，记录参数和结果', self.client.get('/reports/1').get_data(as_text=True))

    def test_wrong_owner_cannot_manage_and_future_meeting_cannot_end(self):
        self.login('student')
        self.assertEqual(self.post('/meetings/2/end').status_code, 403)
        self.assertEqual(self.client.get('/meetings/new').status_code, 403)
        db = get_db()
        db.execute('UPDATE users SET is_organizer=1 WHERE id=3')
        db.commit()
        self.assertFalse(can_manage_meeting(3,2))
        self.assertEqual(self.post('/meetings/2/end').status_code, 403)
        # Ownership alone does not suffice after organization permission is revoked.
        db.execute('UPDATE users SET is_organizer=0 WHERE id=2')
        db.commit()
        self.login('organizer')
        self.assertEqual(self.post('/meetings/2/end').status_code, 403)
        self.login('teacher')
        self.assertEqual(self.post('/meetings/2/end').status_code, 409)

    def test_csrf_authentication_and_download_login(self):
        self.assertEqual(self.client.get('/').status_code, 302)
        self.assertEqual(self.client.get('/attachments/1/download').status_code, 302)
        self.assertEqual(self.client.post('/login', data={'username':'teacher','password':'Demo12345!'}).status_code, 400)
        self.client.get('/login')
        self.assertIn('账号或密码不正确', self.post('/login', username='teacher', password='wrong').get_data(as_text=True))
        self.assertEqual(self.login('teacher').status_code, 302)
        self.assertEqual(self.client.post('/logout').status_code, 400)
        self.assertEqual(self.client.post('/logout', data={'csrf_token':'无效令牌'}).status_code, 400)
        self.assertEqual(self.post('/logout').status_code, 302)
        self.assertEqual(self.client.get('/').status_code, 302)

    def test_result_attachment_permissions_and_student_cannot_review(self):
        self.login('student')
        self.assertEqual(self.post('/tasks/2/updates', action='submit', body='测试结果',
            attachment=(io.BytesIO(b'%PDF-1.4\nresult'), 'result.pdf')).status_code, 302)
        aid = get_db().execute('SELECT id FROM attachments WHERE update_id IS NOT NULL').fetchone()[0]
        self.check_download(aid)
        submission = get_db().execute("SELECT id FROM task_updates WHERE task_id=2 AND kind='submit'").fetchone()[0]
        self.assertEqual(self.post('/tasks/2/review', decision='approve', body='自己通过',
            submission_id=str(submission)).status_code, 403)
        self.login('organizer')
        self.check_download(aid, 403)
        self.login('teacher')
        self.check_download(aid)

    def test_create_validation_and_material_missing(self):
        self.login('organizer')
        bad = self.post('/meetings/new', title='t', location='x', start_at='2025-01-02T14:00',
            end_at='2025-01-02T15:00', invited=['1'], reporter=['3'], confirmed='yes')
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(get_material_status(1)[0]['missing'], ['PPT'])
        self.assertEqual(get_material_status(2)[0]['missing'], ['汇报','PPT'])
        self.assertEqual(get_db().execute('SELECT @@foreign_key_checks').fetchone()[0], 1)
        with self.assertRaises(pymysql.IntegrityError):
            get_db().execute('INSERT INTO invitations VALUES (999999,3,0,0,0)')

    def test_all_pages_render_for_each_role(self):
        for username in ('teacher','organizer','student'):
            self.login(username)
            for path in ('/','/meetings/1','/meetings/2','/history'):
                self.assertEqual(self.client.get(path).status_code, 200, (username,path))
            if username != 'organizer':
                for path in ('/reports/1','/tasks/1','/tasks/2'):
                    self.assertEqual(self.client.get(path).status_code, 200, (username,path))
            if username != 'student':
                self.assertEqual(self.client.get('/meetings/new').status_code, 200)
        self.assertEqual(self.client.get('/meetings/999').status_code, 404)


if __name__ == '__main__':
    unittest.main()
