import io

from groupmeet.db import get_db
from tests.test_workflow import MySQLWorkflowFixture


class UserFeedbackTests(MySQLWorkflowFixture):
    def fetch_post(self, path, **data):
        with self.client.session_transaction() as session:
            data['csrf_token'] = session.setdefault('csrf_token', 'test-csrf')
        return self.client.post(path, data=data, headers={'X-Form-Submit':'fetch'})

    def test_teacher_report_entry_and_direct_write_are_denied(self):
        self.login('teacher')
        page = self.client.get('/meetings/2').get_data(as_text=True)
        self.assertNotIn('提交我的汇报',page)
        self.assertNotIn('修改我的汇报',page)
        self.assertEqual(self.client.get('/meetings/2/report').status_code,403)
        self.assertEqual(self.post('/meetings/2/report',title='教师汇报',progress='测试').status_code,403)
        self.assertFalse(get_db().execute('SELECT 1 FROM reports WHERE author_id=1').fetchone())
        self.assertEqual(self.client.get('/reports/1').status_code,200)
        self.post('/logout')
        self.login('student')
        self.assertIn('提交我的汇报',self.client.get('/meetings/2').get_data(as_text=True))

    def test_teacher_cannot_be_selected_as_expected_reporter(self):
        self.login('teacher')
        before=get_db().execute('SELECT COUNT(*) FROM meetings').fetchone()[0]
        response=self.post('/meetings/new',title='非法教师汇报',location='302',
            start_at='2025-01-02T14:00',end_at='2025-01-02T15:00',
            invited=['1','2','3'],required=['1','3'],reporter=['1'],ppt_required=['1'],confirmed='yes')
        self.assertEqual(response.status_code,400)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM meetings').fetchone()[0],before)

    def test_remember_login_is_optional_and_logout_revokes_browser_session(self):
        self.client.get('/login')
        normal=self.post('/login',username='student',password='Demo12345!')
        self.assertNotIn('Expires=',normal.headers['Set-Cookie'])
        with self.client.session_transaction() as session:
            self.assertFalse(session.permanent)
            self.assertNotIn('password',session)
        self.post('/logout')
        remembered=self.post('/login',username='student',password='Demo12345!',remember='yes')
        self.assertIn('Expires=',remembered.headers['Set-Cookie'])
        with self.client.session_transaction() as session:
            self.assertTrue(session.permanent)
            self.assertNotIn('password',session)
            self.assertNotIn('Demo12345!',str(dict(session)))
        self.assertEqual(self.app.permanent_session_lifetime.days,30)
        self.post('/logout')
        self.assertEqual(self.client.get('/').status_code,302)

    def test_fetch_success_preserves_flash_until_actual_navigation(self):
        self.login('student')
        response=self.fetch_post('/meetings/2/report',title='异步汇报',progress='保留提交成功提示')
        self.assertEqual(response.status_code,200)
        self.assertEqual(response.mimetype,'application/json')
        self.assertIn('/reports/',response.json['redirect'])
        self.assertIn('汇报已保存',self.client.get(response.json['redirect']).get_data(as_text=True))
        self.post('/logout')
        expired=self.fetch_post('/meetings/2/report',title='未登录',progress='测试')
        self.assertEqual(expired.status_code,401)
        self.assertEqual(expired.json['login_url'],'/login')

    def test_fetch_upload_error_does_not_save_partial_data_and_exposes_current_csrf(self):
        self.login('student')
        response=self.fetch_post('/meetings/2/report',title='待修改汇报',progress='保留正文',
                                 ppt=(io.BytesIO(b'bad'), '错误.pptx'))
        self.assertEqual(response.status_code,400)
        self.assertIn('附件内容与文件格式不符',response.get_data(as_text=True))
        self.assertIn('name="csrf-token"',response.get_data(as_text=True))
        self.assertFalse(get_db().execute('SELECT 1 FROM reports WHERE meeting_id=2').fetchone())
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM attachments').fetchone()[0],0)
