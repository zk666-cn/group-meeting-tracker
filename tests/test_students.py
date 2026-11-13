import io
from unittest.mock import patch
from werkzeug.security import check_password_hash
from groupmeet.db import get_db
from groupmeet.students import academic_year
from tests.test_workflow import MySQLWorkflowFixture


class StudentAccountTests(MySQLWorkflowFixture):
    def upload(self, path, body=None):
        return self.post(path, students=(io.BytesIO((body or '姓名,学号,入学年份,培养层次\n新学生,20260001,2026,硕士\n').encode('utf-8-sig')), '名单.csv'))

    def test_teacher_import_preview_credentials_and_duplicate_skip(self):
        self.login('teacher')
        before = get_db().execute('SELECT COUNT(*) FROM users').fetchone()[0]
        self.assertEqual(self.upload('/students/preview').get_json()['new_count'], 1)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM users').fetchone()[0], before)
        result = self.upload('/students/import').get_json()
        credential = result['credentials'][0]
        user = get_db().execute("SELECT * FROM users WHERE username='20260001'").fetchone()
        self.assertEqual((user['role'],user['is_organizer'],user['entry_year'],user['study_level']),('student',0,2026,'硕士'))
        self.assertEqual(credential['username'], '20260001')
        self.assertEqual(credential['password'], '123456')
        self.assertTrue(check_password_hash(user['password_hash'], credential['password']))
        self.assertNotEqual(user['password_hash'], credential['password'])
        self.assertEqual(self.upload('/students/import').get_json()['skipped'], ['20260001'])
        self.assertEqual(get_db().execute('SELECT password_hash FROM users WHERE id=%s',(user['id'],)).fetchone()[0],user['password_hash'])
        self.post('/logout')
        self.assertEqual(self.post('/login',username=credential['username'],password=credential['password']).status_code,302)

    def test_import_validation_all_or_nothing_and_teacher_permission(self):
        self.login('teacher')
        for body in ['姓名,学号,入学年份,培养层次\n甲,20260001,2026,硕士\n乙,20260001,2025,博士\n',
                     '姓名,学号,入学年份,培养层次\n甲,20260001,abc,硕士\n',
                     '姓名,学号,入学年份,培养层次\n甲,20260001,2026,未知\n']:
            self.assertEqual(self.upload('/students/import',body).status_code,400)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM users').fetchone()[0],3)
        self.login('organizer')
        self.assertEqual(self.upload('/students/preview').status_code,403)
        self.assertEqual(self.upload('/students/import').status_code,403)

    def test_grade_rollover_profile_and_departure_preserve_history(self):
        self.login('teacher')
        self.assertEqual(self.post('/students/3/manage',action='profile',entry_year='2025',study_level='硕士').status_code,302)
        with patch('groupmeet.students.today',return_value='2026-08-31'):
            rows=self.client.get('/api/students').get_json()['data']['students']
            self.assertEqual(next(s for s in rows if s['id']==3)['grade'],'硕士一年级')
        with patch('groupmeet.students.today',return_value='2026-09-01'):
            rows=self.client.get('/api/students').get_json()['data']['students']
            self.assertEqual(next(s for s in rows if s['id']==3)['grade'],'硕士二年级')
        other=self.app.test_client();other.get('/api/session')
        with other.session_transaction() as session: token=session['csrf_token']
        other.post('/login',data=dict(username='student',password='Demo12345!',csrf_token=token))
        self.assertEqual(self.post('/students/3/manage',action='graduated').status_code,302)
        self.assertEqual(other.get('/api/dashboard').status_code,401)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM reports WHERE author_id=3').fetchone()[0],1)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM tasks WHERE owner_id=3').fetchone()[0],2)
        self.assertNotIn('周同学',self.client.get('/meetings/new').get_data(as_text=True))
        self.assertEqual(self.post('/students/1/manage',action='withdrawn').status_code,404)

    def test_teacher_invitation_rotation_pause_and_account_reset(self):
        self.login('teacher')
        self.post('/join-settings',action='rotate')
        code=self.client.get('/api/join-settings').get_json()['data']['settings']['invite_code']
        self.post('/join-settings',action='rotate')
        self.assertNotEqual(code,self.client.get('/api/join-settings').get_json()['data']['settings']['invite_code'])
        result=self.post('/students/3/manage',action='reset').get_json()
        self.assertEqual(len(result['credentials']),1)
        self.post('/join-settings',action='pause')
        self.post('/logout')
        self.assertFalse(self.client.get('/api/register').get_json()['data']['registration_open'])
        self.assertEqual(self.post('/login',username='student',password='Demo12345!').status_code,200)
        self.assertEqual(self.post('/login',username='student',password=result['credentials'][0]['password']).status_code,302)

    def test_short_study_levels_import_and_profile(self):
        self.login('teacher')
        result=self.upload('/students/import','姓名,学号,入学年份,培养层次\n博同学,20269001,2026,博\n硕同学,20269002,2026,硕\n本同学,20269003,2026,本\n')
        self.assertEqual(result.status_code,200)
        levels=get_db().execute("SELECT study_level FROM users WHERE username IN ('20269001','20269002','20269003') ORDER BY username").fetchall()
        self.assertEqual([r['study_level'] for r in levels],['博士','硕士','本科生'])
        self.assertEqual(self.post('/students/3/manage',action='profile',entry_year='2026',study_level='博').status_code,302)
        self.assertEqual(get_db().execute('SELECT study_level FROM users WHERE id=3').fetchone()[0],'博士')
