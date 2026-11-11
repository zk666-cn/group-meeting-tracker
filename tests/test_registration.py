from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from werkzeug.security import check_password_hash

from groupmeet.db import get_db
from tests.test_workflow import MySQLWorkflowFixture


class RegistrationTests(MySQLWorkflowFixture):
    def register_student(self, **overrides):
        values = dict(username='new_student', name='新同学', password='NewPass123!',
                      confirm_password='NewPass123!')
        values.update(overrides)
        return self.post('/register', **values)

    def test_registration_page_link_and_csrf(self):
        self.assertIn('href="/register"', self.client.get('/login').get_data(as_text=True))
        page = self.client.get('/register')
        self.assertEqual(page.status_code, 200)
        self.assertIn('创建学生账号', page.get_data(as_text=True))
        self.assertNotIn('name="role"', page.get_data(as_text=True))
        self.assertEqual(self.client.post('/register',data=dict(username='abc',name='同学',
            password='NewPass123!',confirm_password='NewPass123!')).status_code,400)
        self.assertEqual(self.client.post('/register',data={'csrf_token':'无效'}).status_code,400)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM users').fetchone()[0],3)

    def test_success_fixed_student_role_hashed_password_and_login(self):
        response = self.register_student(role='teacher', is_organizer='1', id='1')
        self.assertEqual(response.status_code,302)
        self.assertEqual(response.headers['Location'],'/login')
        row = get_db().execute('SELECT * FROM users WHERE username=%s',('new_student',)).fetchone()
        self.assertEqual(row['role'],'student')
        self.assertEqual(row['is_organizer'],0)
        self.assertEqual(row['name'],'新同学')
        self.assertNotEqual(row['password_hash'],'NewPass123!')
        self.assertTrue(check_password_hash(row['password_hash'],'NewPass123!'))
        with self.client.session_transaction() as session:
            self.assertNotIn('user_id',session)
        self.assertEqual(self.post('/login',username='new_student',password='NewPass123!').status_code,302)
        self.assertIn('新同学',self.client.get('/').get_data(as_text=True))

    def test_validation_keeps_passwords_out_of_error_response(self):
        for changed in (
            {'username':'ab'}, {'username':'x'*33}, {'username':'含中文'}, {'username':'a b'},
            {'username':"bad'--"}, {'name':'   '}, {'name':'新'*81}, {'name':'新\n同学'},
            {'password':'short'}, {'password':'x'*129}, {'password':' '*8},
            {'confirm_password':'Different123!'},
        ):
            response = self.register_student(**changed)
            self.assertEqual(response.status_code,400,changed.keys())
            body = response.get_data(as_text=True)
            self.assertNotIn('NewPass123!',body)
            self.assertNotIn('Different123!',body)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM users').fetchone()[0],3)

    def test_duplicate_account_preserves_existing_password_and_role(self):
        original = dict(get_db().execute("SELECT * FROM users WHERE username='teacher'").fetchone())
        self.assertEqual(self.register_student(username='teacher').status_code,409)
        self.assertEqual(dict(get_db().execute("SELECT * FROM users WHERE username='teacher'").fetchone()),original)
        self.assertEqual(self.register_student().status_code,302)
        self.assertEqual(self.register_student().status_code,409)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM users').fetchone()[0],4)

    def test_concurrent_same_username_creates_one_account(self):
        barrier = Barrier(2)

        def submit():
            with self.app.test_client() as client:
                client.get('/register')
                with client.session_transaction() as session:
                    token = session['csrf_token']
                barrier.wait(timeout=10)
                return client.post('/register',data=dict(username='same_student',name='并发同学',
                    password='NewPass123!',confirm_password='NewPass123!',csrf_token=token)).status_code

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = [executor.submit(submit) for _ in range(2)]
            self.assertEqual(sorted(f.result(timeout=20) for f in results),[302,409])
        self.assertEqual(get_db().execute("SELECT COUNT(*) FROM users WHERE username='same_student'").fetchone()[0],1)

    def test_new_student_cannot_join_old_meetings_or_read_private_records(self):
        self.register_student()
        self.post('/login',username='new_student',password='NewPass123!')
        for path in ('/meetings/new','/reports/1','/tasks/1','/meetings/2/report'):
            self.assertEqual(self.client.get(path).status_code,403,path)
        self.assertEqual(self.post('/meetings/2/end').status_code,403)
        self.assertEqual(self.post('/reports/1/comments',body='越权').status_code,403)
        self.assertEqual(self.post('/tasks/1/review',decision='approve',body='越权',submission_id='2').status_code,403)
        uid=get_db().execute("SELECT id FROM users WHERE username='new_student'").fetchone()[0]
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM invitations WHERE user_id=%s',(uid,)).fetchone()[0],0)
        self.assertNotIn('基线模型与对照实验进展',self.client.get('/history?student=3').get_data(as_text=True))

    def test_teacher_can_invite_registered_student_to_new_meeting(self):
        self.register_student()
        uid=get_db().execute("SELECT id FROM users WHERE username='new_student'").fetchone()[0]
        self.login('teacher')
        self.assertIn('新同学',self.client.get('/meetings/new').get_data(as_text=True))
        created=self.post('/meetings/new',title='注册后新组会',location='302',
            start_at='2025-01-02T14:00',end_at='2025-01-02T15:00',invited=['1',str(uid)],
            required=['1',str(uid)],reporter=[str(uid)],ppt_required=[str(uid)],confirmed='yes')
        self.assertEqual(created.status_code,302)
        mid=get_db().execute('SELECT MAX(id) FROM meetings').fetchone()[0]
        self.post('/logout')
        self.post('/login',username='new_student',password='NewPass123!')
        self.assertEqual(self.post(f'/meetings/{mid}/report',title='新成员汇报',progress='本次进展').status_code,302)
        self.assertEqual(get_db().execute('SELECT author_id FROM reports WHERE meeting_id=%s',(mid,)).fetchone()[0],uid)

    def test_logged_in_user_is_redirected_without_registering_another_account(self):
        self.login('teacher')
        self.assertEqual(self.client.get('/register').status_code,302)
        self.assertEqual(self.register_student().status_code,302)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM users').fetchone()[0],3)
