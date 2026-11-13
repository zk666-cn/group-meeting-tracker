import io
from groupmeet.db import get_db
from tests.test_workflow import MySQLWorkflowFixture, pptx


class StudentMentorTests(MySQLWorkflowFixture):
    def prepare(self):
        self.login('teacher')
        self.post('/students/2/manage',action='profile',entry_year='2025',study_level='博士')
        self.post('/students/2/manage',action='revoke_organizer')
        self.post('/students/3/manage',action='profile',entry_year='2026',study_level='硕士')
        result=self.post('/students/import',students=(io.BytesIO('姓名,学号,入学年份,培养层次\n其他硕士,20269991,2026,硕\n'.encode('utf-8-sig')),'名单.csv'))
        self.assertEqual(result.status_code,200)
        self.other=get_db().execute("SELECT id FROM users WHERE username='20269991'").fetchone()[0]

    def assign(self, mentor='2'):
        return self.post('/students/3/manage',action='profile',entry_year='2026',study_level='硕士',assistant_mentor_id=mentor)

    def test_only_masters_may_optionally_have_an_eligible_mentor(self):
        self.prepare()
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM student_mentors').fetchone()[0],0)
        for mentor in ['1',str(self.other),'3','99999','bad']:
            self.assertEqual(self.assign(mentor).status_code,400)
        self.assertEqual(self.assign().status_code,302)
        for level in ['博士','本科生']:
            self.assertEqual(self.post('/students/3/manage',action='profile',entry_year='2026',study_level=level,assistant_mentor_id='2').status_code,400)
        self.assertEqual(self.assign('').status_code,302)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM student_mentors').fetchone()[0],0)
        self.post('/logout');self.login('student')
        self.assertEqual(self.assign().status_code,403)

    def test_doctoral_mentor_reads_only_advisee_report_and_ppt_without_teacher_privileges(self):
        self.prepare();self.assign()
        self.assertEqual(self.post('/meetings/new',title='指导权限测试',location='302',start_at='2025-01-01T14:00',end_at='2025-01-01T15:00',invited=['1','2','3',str(self.other)],required=['1'],reporter=['3',str(self.other)],confirmed='yes').status_code,302)
        mid=get_db().execute('SELECT MAX(id) FROM meetings').fetchone()[0]
        for username in ['student','20269991']:
            self.post('/logout');self.post('/login',username=username,password='Demo12345!' if username=='student' else '123456')
            self.assertEqual(self.post(f'/meetings/{mid}/report',title='私人进展',progress='尚未共享',ppt=(pptx(),'汇报.pptx')).status_code,302)
        reports=get_db().execute('SELECT id,author_id FROM reports WHERE meeting_id=%s ORDER BY id',(mid,)).fetchall()
        rid,other_rid=reports[0]['id'],reports[1]['id']
        attachment=get_db().execute('SELECT id FROM attachments WHERE report_id=%s',(rid,)).fetchone()[0]
        self.post('/logout');self.login('teacher');self.post(f'/meetings/{mid}/end')
        self.post(f'/reports/{rid}/comments',body='教师私下点评',task_title='正式任务',requirement='结果',due_date='2098-01-01')
        task_id=get_db().execute('SELECT MAX(id) FROM tasks').fetchone()[0]
        self.post('/logout');self.login('organizer')
        identity=self.client.get('/api/session').json['user']
        self.assertTrue(identity['is_student_mentor']);self.assertEqual(identity['role'],'student');self.assertEqual(identity['is_organizer'],0)
        self.assertEqual(self.client.get('/api/meetings/new').status_code,200)
        self.assertEqual(self.client.get('/api/meetings/collect').status_code,200)
        self.assertEqual(self.post(f'/meetings/{mid}/end').status_code,403)
        data=self.client.get(f'/api/reports/{rid}').json['data']
        self.assertFalse(data['private']);self.assertEqual(data['comments'],[]);self.assertEqual(data['tasks'],[])
        self.check_download(attachment)
        self.assertEqual(self.client.get(f'/api/reports/{other_rid}').status_code,403)
        history=self.client.get('/api/history?student=3').json['data']
        self.assertEqual(history['tasks'],[]);self.assertTrue(history['guidance_view'])
        self.assertTrue(all(r['comment_count']==0 for r in history['reports']))
        self.assertEqual(self.client.get(f'/api/history?student={self.other}').status_code,403)
        before=get_db().execute('SELECT COUNT(*) FROM tasks').fetchone()[0]
        self.assertEqual(self.post(f'/reports/{rid}/feedback',kind='peer',body='指导建议').status_code,302)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM tasks').fetchone()[0],before)
        self.assertEqual(self.post(f'/reports/{rid}/comments',body='伪造正式点评').status_code,403)
        self.assertEqual(self.post(f'/tasks/{task_id}/review',decision='approve').status_code,403)
        self.assertEqual(self.client.get(f'/api/tasks/{task_id}').status_code,403)

    def test_removal_or_doctoral_level_change_immediately_revokes_scope_and_organization(self):
        self.prepare();self.assign();self.post('/logout');self.login('organizer')
        self.assertEqual(self.client.get('/api/reports/1').status_code,200)
        self.create_past_meeting()
        own=get_db().execute('SELECT MAX(id) FROM meetings').fetchone()[0]
        self.assertTrue(self.client.get(f'/api/meetings/{own}').json['data']['can_manage'])
        self.post('/logout');self.login('teacher')
        self.post('/students/2/manage',action='profile',entry_year='2025',study_level='硕士')
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM student_mentors').fetchone()[0],0)
        self.post('/logout');self.login('organizer')
        self.assertFalse(self.client.get('/api/session').json['user']['is_student_mentor'])
        self.assertEqual(self.client.get('/api/reports/1').status_code,403)
        self.assertEqual(self.client.get('/api/meetings/new').status_code,403)
        self.assertFalse(self.client.get(f'/api/meetings/{own}').json['data']['can_manage'])

    def test_teacher_mentor_assignment_titles_and_departure_keep_records(self):
        self.prepare()
        self.post('/join-settings',action='rotate')
        code=self.client.get('/api/join-settings').json['data']['settings']['invite_code']
        self.post('/logout');self.post('/register',username='assistant',name='讲师',academic_title='讲师',password='Mentor123!',confirm_password='Mentor123!',join_code=code)
        uid=get_db().execute("SELECT id FROM users WHERE username='assistant'").fetchone()[0]
        self.login('teacher');self.assertEqual(self.assign(str(uid)).status_code,302)
        row=next(s for s in self.client.get('/api/students').json['data']['students'] if s['id']==3)
        self.assertEqual(row['assistant_mentor_title'],'讲师')
        self.assertEqual(self.post(f'/mentors/{uid}/profile',academic_title='副教授').status_code,302)
        self.assertEqual(self.post(f'/mentors/{uid}/profile',academic_title='助教').status_code,400)
        self.post('/mentors/'+str(uid)+'/type',mentor_type='primary')
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM student_mentors').fetchone()[0],0)
        self.post('/mentors/'+str(uid)+'/type',mentor_type='assistant');self.assign(str(uid))
        self.post('/students/3/manage',action='graduated')
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM student_mentors').fetchone()[0],0)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM reports WHERE author_id=3').fetchone()[0],1)
