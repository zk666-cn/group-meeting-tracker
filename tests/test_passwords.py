from werkzeug.security import check_password_hash

from groupmeet.db import get_db
from tests.test_workflow import MySQLWorkflowFixture


class PasswordTests(MySQLWorkflowFixture):
    def other_login(self):
        client = self.app.test_client()
        token = client.get('/api/session').json['csrf_token']
        client.post('/login', data=dict(username='student', password='Demo12345!', csrf_token=token))
        return client

    def test_change_validates_old_and_confirmation_then_revokes_other_sessions(self):
        self.login('student')
        other = self.other_login()
        original = get_db().execute('SELECT password_hash FROM users WHERE id=3').fetchone()[0]
        for fields in [dict(current_password='wrong',new_password='Changed123!',confirm_password='Changed123!'),
                       dict(current_password='Demo12345!',new_password='Changed123!',confirm_password='Mismatch'),
                       dict(current_password='Demo12345!',new_password='123',confirm_password='123'),
                       dict(current_password='Demo12345!',new_password='Demo12345!',confirm_password='Demo12345!')]:
            self.assertEqual(self.post('/account/password',**fields).status_code,400)
            self.assertEqual(get_db().execute('SELECT password_hash FROM users WHERE id=3').fetchone()[0],original)
        self.assertEqual(self.post('/account/password',current_password='Demo12345!',new_password='Changed123!',confirm_password='Changed123!').status_code,302)
        self.assertEqual(self.client.get('/api/account/password').status_code,200)
        self.assertEqual(other.get('/api/dashboard').status_code,401)
        user = get_db().execute('SELECT * FROM users WHERE id=3').fetchone()
        self.assertEqual(user['auth_version'],1)
        self.assertTrue(check_password_hash(user['password_hash'],'Changed123!'))
        self.post('/logout')
        self.assertEqual(self.post('/login',username='student',password='Demo12345!').status_code,200)
        self.assertEqual(self.post('/login',username='student',password='Changed123!').status_code,302)

    def test_teacher_reset_revokes_student_sessions_and_keeps_teacher_logged_in(self):
        other=self.other_login()
        self.login('teacher')
        response=self.post('/students/3/manage',action='reset')
        self.assertEqual(response.json['credentials'][0]['password'],'123456')
        self.assertEqual(other.get('/api/dashboard').status_code,401)
        self.assertEqual(self.client.get('/api/students').status_code,200)
        self.post('/logout')
        self.assertEqual(self.post('/login',username='student',password='123456').status_code,302)
        self.assertEqual(self.client.get('/forgot-password').status_code,404)
        self.assertEqual(self.client.get('/api/forgot-password').status_code,404)
