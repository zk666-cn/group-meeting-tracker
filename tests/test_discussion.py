from groupmeet.db import get_db
from tests.test_workflow import MySQLWorkflowFixture


class DiscussionTests(MySQLWorkflowFixture):
    def test_teacher_grants_and_revokes_organizer_without_material_privilege(self):
        self.login('student')
        self.assertEqual(self.post('/students/3/manage',action='grant_organizer').status_code,403)
        self.login('teacher')
        self.assertEqual(self.post('/students/3/manage',action='grant_organizer').status_code,302)
        self.login('student')
        self.assertEqual(self.client.get('/api/meetings/new').status_code,200)
        self.assertEqual(self.post('/meetings/2/end').status_code,403)
        self.login('teacher')
        self.post('/students/3/manage',action='revoke_organizer')
        self.login('student')
        self.assertEqual(self.client.get('/api/meetings/new').status_code,403)
        self.login('teacher')
        self.post('/students/3/manage',action='graduated')
        self.assertEqual(self.post('/students/3/manage',action='grant_organizer').status_code,409)

    def test_external_experts_are_meeting_records_not_accounts_and_validate_atomically(self):
        self.login('organizer')
        values=dict(title='专家参加的组会',location='302',start_at='2025-01-02T14:00',end_at='2025-01-02T15:00',
                    invited=['1','2','3'],required=['1'],reporter=['3'],confirmed='yes',guest_name=['外校专家'],guest_affiliation=['某大学'])
        result=self.post('/meetings/new',**values)
        self.assertEqual(result.status_code,302)
        mid=get_db().execute('SELECT MAX(id) FROM meetings').fetchone()[0]
        payload=self.client.get(f'/api/meetings/{mid}').get_json()['data']
        self.assertEqual(payload['guests'][0]['name'],'外校专家')
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM users').fetchone()[0],3)
        count=get_db().execute('SELECT COUNT(*) FROM meetings').fetchone()[0]
        values.update(guest_name=[''],guest_affiliation=['某大学'])
        self.assertEqual(self.post('/meetings/new',**values).status_code,400)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM meetings').fetchone()[0],count)

    def test_peer_feedback_private_visibility_and_no_teacher_task_rights(self):
        self.login('organizer')
        self.assertEqual(self.post('/reports/1/feedback',kind='peer',body='建议甲').status_code,403)
        get_db().execute('UPDATE reports SET shared=1 WHERE id=1')
        self.assertEqual(self.post('/reports/1/feedback',kind='peer',body='建议甲',author_id='1',task_title='伪造任务').status_code,302)
        row=get_db().execute('SELECT author_id,kind FROM report_feedback').fetchone()
        self.assertEqual((row['author_id'],row['kind']),(2,'peer'))
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM tasks').fetchone()[0],2)
        self.assertEqual(self.post('/reports/1/comments',body='越权点评').status_code,403)
        get_db().execute("INSERT INTO users (username,name,password_hash,role) SELECT 'other_student','另一位学生',password_hash,'student' FROM users WHERE id=3")
        self.login('other_student')
        self.assertEqual(self.client.get('/api/reports/1').get_json()['data']['feedback'],[])
        self.assertEqual(self.post('/reports/1/feedback',kind='peer',body='普通学生建议').status_code,302)
        own=self.client.get('/api/reports/1').get_json()['data']
        self.assertEqual([f['body'] for f in own['feedback']],['普通学生建议'])
        self.assertEqual(own['comments'],[])
        self.login('student')
        self.assertEqual(len(self.client.get('/api/reports/1').get_json()['data']['feedback']),2)
        self.login('teacher')
        self.assertEqual(len(self.client.get('/api/reports/1').get_json()['data']['feedback']),2)
        get_db().execute('UPDATE reports SET shared=0 WHERE id=1')
        self.login('organizer')
        self.assertEqual(self.client.get('/api/reports/1').status_code,403)

    def test_expert_notes_validate_meeting_source_recorder_and_private_report_access(self):
        guest=get_db().execute("INSERT INTO meeting_guests (meeting_id,name,affiliation) VALUES (1,'外校专家','某大学')").lastrowid
        other=get_db().execute("INSERT INTO meeting_guests (meeting_id,name,affiliation) VALUES (2,'其他场专家','另一大学')").lastrowid
        self.login('organizer')
        self.assertEqual(self.post('/reports/1/feedback',kind='expert',guest_id=str(guest),body='私有报告专家意见').status_code,403)
        get_db().execute('UPDATE reports SET shared=1 WHERE id=1')
        self.assertEqual(self.post('/reports/1/feedback',kind='expert',guest_id=str(other),body='错误来源').status_code,400)
        self.assertEqual(self.post('/reports/1/feedback',kind='expert',guest_id=str(guest),body='专家建议',author_id='1').status_code,302)
        note=self.client.get('/api/reports/1').get_json()['data']['feedback'][0]
        self.assertEqual((note['expert_name'],note['author_name']),('外校专家','林同学'))
        get_db().execute('UPDATE users SET is_organizer=0 WHERE id=2')
        self.assertEqual(self.post('/reports/1/feedback',kind='expert',guest_id=str(guest),body='撤权后').status_code,403)
        self.login('teacher')
        get_db().execute('UPDATE reports SET shared=0 WHERE id=1')
        self.assertEqual(self.post('/reports/1/feedback',kind='expert',guest_id=str(guest),body='导师代录私有汇报').status_code,302)
