import json
from groupmeet.db import get_db
from tests.test_workflow import MySQLWorkflowFixture


class MentorTests(MySQLWorkflowFixture):
    def register_assistant(self):
        self.login('teacher')
        self.post('/join-settings',action='rotate')
        code=self.client.get('/api/join-settings').json['data']['settings']['invite_code']
        self.post('/logout')
        result=self.post('/register',username='assistant',name='协同老师',password='Assistant123!',confirm_password='Assistant123!',join_code=code,mentor_type='primary',academic_title='副教授')
        self.assertEqual(result.status_code,302)
        return get_db().execute("SELECT id FROM users WHERE username='assistant'").fetchone()[0]

    def test_invitation_assigns_assistant_server_side_and_exposes_title(self):
        uid=self.register_assistant()
        user=get_db().execute('SELECT * FROM users WHERE id=%s',(uid,)).fetchone()
        self.assertEqual((user['role'],user['mentor_type'],user['is_organizer']),('teacher','assistant',0))
        self.post('/login',username='assistant',password='Assistant123!')
        self.assertEqual(self.client.get('/api/session').json['user']['mentor_type'],'assistant')
        settings=self.client.get('/api/join-settings').json['data']
        self.assertFalse(settings['can_assign_mentors'])
        self.assertEqual(len(settings['mentors']),2)
        self.assertEqual(self.post(f'/mentors/{uid}/type',mentor_type='primary').status_code,403)
        self.post('/logout');self.login('student')
        self.assertEqual(self.post(f'/mentors/{uid}/type',mentor_type='assistant').status_code,403)

    def test_primary_assigns_titles_and_keeps_at_least_one_primary(self):
        uid=self.register_assistant();self.login('teacher')
        self.assertEqual(self.post('/mentors/1/type',mentor_type='assistant').status_code,409)
        self.assertEqual(self.post('/mentors/3/type',mentor_type='assistant').status_code,404)
        self.assertEqual(self.post(f'/mentors/{uid}/type',mentor_type='wrong').status_code,400)
        self.assertEqual(self.post(f'/mentors/{uid}/type',mentor_type='primary').status_code,302)
        self.assertEqual(self.post('/mentors/1/type',mentor_type='assistant').status_code,302)
        self.assertEqual(self.client.get('/api/session').json['user']['mentor_type'],'assistant')
        self.assertEqual(self.post(f'/mentors/{uid}/type',mentor_type='assistant').status_code,403)

    def test_assistant_independently_publishes_collects_comments_and_reviews(self):
        uid=self.register_assistant();self.post('/login',username='assistant',password='Assistant123!')
        self.create_past_meeting()
        meeting=get_db().execute('SELECT * FROM meetings ORDER BY id DESC LIMIT 1').fetchone()
        self.assertEqual((meeting['organizer_id'],meeting['status']),(uid,'published'))
        self.assertEqual(self.client.get('/api/meetings/collect').status_code,200)
        self.assertEqual(self.post('/meetings/collect',title='协同排期',location='302',duration_minutes='60',deadline='2098-01-01T20:00',ranges=json.dumps([dict(date='2098-01-03',start='14:00',end='16:00')]),invited=[str(uid),'3'],required=[str(uid)],reporter=['3']).status_code,302)
        self.assertEqual(self.client.get('/api/reports/1').status_code,200)
        self.assertEqual(self.client.get('/api/meetings/1/report').status_code,403)
        self.assertEqual(self.post('/reports/1/comments',body='协同指导',task_title='补充实验',requirement='对照',due_date='2098-01-03').status_code,302)
        submission=get_db().execute("SELECT id FROM task_updates WHERE task_id=1 AND kind='submit'").fetchone()[0]
        self.assertEqual(self.post('/tasks/1/review',decision='approve',body='通过',submission_id=str(submission)).status_code,302)

    def test_teacher_handover_can_choose_assistant(self):
        uid=self.register_assistant();self.login('teacher')
        self.assertEqual(self.post('/meetings/2/handover',organizer_id=str(uid),reason='小导师负责本场').status_code,302)
        self.assertEqual(get_db().execute('SELECT organizer_id FROM meetings WHERE id=2').fetchone()[0],uid)
        self.post('/logout');self.post('/login',username='assistant',password='Assistant123!')
        self.assertTrue(self.client.get('/api/meetings/2').json['data']['can_manage'])
