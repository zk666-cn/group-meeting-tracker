from pathlib import Path

from groupmeet.db import get_db
from tests.test_workflow import MySQLWorkflowFixture


class VueTests(MySQLWorkflowFixture):
    def vue_post(self, path, **values):
        with self.client.session_transaction() as session:
            values['csrf_token'] = session['csrf_token']
        return self.client.post(path, data=values, headers={'X-Client': 'vue', 'X-Form-Submit': 'fetch'})

    def test_session_api_and_login_remember(self):
        info = self.client.get('/api/session').get_json()
        self.assertIsNone(info['user'])
        self.assertTrue(info['csrf_token'])
        self.assertEqual(self.client.get('/api/dashboard').status_code, 401)
        response = self.vue_post('/login', username='student', password='Demo12345!', remember='yes')
        self.assertEqual(response.get_json()['redirect'], '/')
        self.assertIn('Expires=', response.headers['Set-Cookie'])
        user = self.client.get('/api/session').get_json()['user']
        self.assertEqual(set(user), {'id', 'username', 'name', 'role', 'is_organizer','mentor_type','academic_title','is_student_mentor'})

    def test_api_privacy_and_teacher_permission(self):
        self.login('student')
        rid = self.save_report(2)
        get_db().execute('UPDATE reports SET progress=%s WHERE id=%s', ('私密进展不可外泄', rid))
        get_db().commit()
        self.login('organizer')
        response = self.client.get('/api/meetings/2')
        report = next(x for x in response.get_json()['data']['reports'] if x['id'] == rid)
        self.assertFalse(report['can_read'])
        self.assertNotIn('progress', report)
        self.assertNotIn('私密进展不可外泄', response.get_data(as_text=True))
        self.assertEqual(self.client.get(f'/api/reports/{rid}').status_code, 403)
        self.login('teacher')
        response = self.client.get(f'/api/reports/{rid}')
        self.assertEqual(response.get_json()['data']['report']['progress'], '私密进展不可外泄')
        self.assertNotIn('stored_name', response.get_data(as_text=True))
        self.assertEqual(self.client.get('/api/meetings/2/report').status_code, 403)

    def test_json_errors_and_csrf_recovery(self):
        self.client.get('/api/session')
        response = self.client.post('/login', data={'csrf_token': 'invalid'}, headers={'X-Client': 'vue'})
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.get_json()['csrf_token'])
        response = self.vue_post('/register', username='a', name='甲', password='short', confirm_password='short')
        self.assertEqual(response.status_code, 400)
        self.assertIn('账号', response.get_json()['data']['error'])
        self.assertEqual(self.client.get('/api/reports/999999').status_code, 401)

    def test_vue_routes_refresh_shell_and_api_are_separate(self):
        self.login('student')
        for route in ['/', '/meetings', '/tasks', '/history', '/tasks/2', '/meetings/2', '/meetings/2/report']:
            response = self.client.get(route, headers={'Accept': 'text/html'})
            self.assertEqual(response.status_code, 200, route)
            self.assertIn('id="app"', response.get_data(as_text=True))
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
        for route in ['/api/dashboard', '/api/meetings', '/api/tasks', '/api/history', '/api/tasks/2']:
            response = self.client.get(route)
            self.assertEqual(response.status_code, 200, route)
            self.assertIsNotNone(response.get_json())
            self.assertNotIn('password_hash', response.get_data(as_text=True))
        self.assertTrue((Path(self.app.static_folder) / 'vue/index.html').exists())
