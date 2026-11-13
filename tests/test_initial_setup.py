from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from groupmeet.db import get_db
from tests.test_workflow import MySQLWorkflowFixture


class InitialSetupTests(MySQLWorkflowFixture):
    def empty_installation(self):
        # Only this fixture's own random test database is cleared.
        for table in ['student_mentors','meeting_assets','meeting_notes','archive_records','attendance_corrections','attendance','leaves','meeting_audit','availability_answers','availability_rounds','report_literature','report_feedback','meeting_guests','attachments','task_updates','tasks','comments','reports','invitations','meetings','registration_settings','users']:
            get_db().execute(f'DELETE FROM {table}')

    def test_empty_installation_can_initialize_without_invitation(self):
        self.empty_installation()
        info = self.client.get('/api/register').get_json()['data']
        self.assertTrue(info['needs_setup'])
        self.assertTrue(info['registration_open'])
        response = self.post('/register', setup='yes', group_name='测试课题组', username='first_teacher',
                             name='首位导师', password='NewPass123!',confirm_password='NewPass123!')
        self.assertEqual(response.status_code,302)
        self.assertEqual(get_db().execute('SELECT role FROM users').fetchone()[0],'teacher')
        self.assertEqual(get_db().execute('SELECT group_name FROM registration_settings').fetchone()[0],'测试课题组')
        info=self.client.get('/api/register').get_json()['data']
        self.assertFalse(info['needs_setup'])
        self.assertFalse(info['registration_open'])
        self.assertEqual(self.post('/register',setup='yes',group_name='抢占',username='second_teacher',name='另一人',password='NewPass123!',confirm_password='NewPass123!').status_code,409)

    def test_existing_records_never_reopen_initial_setup(self):
        info=self.client.get('/api/register').get_json()['data']
        self.assertFalse(info['needs_setup'])
        self.assertEqual(self.post('/register',setup='yes',group_name='覆盖',username='attacker',name='另一人',password='NewPass123!',confirm_password='NewPass123!').status_code,409)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM users').fetchone()[0],3)

    def test_concurrent_initialization_only_one_teacher_and_group(self):
        self.empty_installation()
        self.client.get('/api/register')
        barrier=Barrier(2)
        def initialize(number):
            with self.app.test_client() as client:
                client.get('/api/register')
                with client.session_transaction() as session: token=session['csrf_token']
                barrier.wait(timeout=10)
                return client.post('/register',data=dict(csrf_token=token,setup='yes',group_name=f'组{number}',username=f'teacher{number}',name='导师',password='NewPass123!',confirm_password='NewPass123!')).status_code
        with ThreadPoolExecutor(max_workers=2) as executor:
            futures=[executor.submit(initialize,n) for n in (1,2)]
            self.assertEqual(sorted(f.result(timeout=20) for f in futures),[302,409])
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM users').fetchone()[0],1)
