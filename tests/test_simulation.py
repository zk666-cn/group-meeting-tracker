import json
import re

from werkzeug.test import Client
from werkzeug.wrappers import Response

from groupmeet.db import get_db
from tests.test_workflow import MySQLWorkflowFixture
from tools.simulation import SimulationWorkspace


class SimulationTests(MySQLWorkflowFixture):
    def setUp(self):
        super().setUp()
        from pathlib import Path
        self.sim = SimulationWorkspace(Path(self.temp.name) / 'simulation')

    def tearDown(self):
        # Delete only databases created inside this test's private directory.
        for path in self.sim.directory.iterdir():
            if path.is_dir() and re.fullmatch(r'groupmeet_sim_[0-9a-f]{32}', path.name):
                with self.admin.cursor() as cursor:
                    cursor.execute(f'DROP DATABASE `{path.name}`')
        super().tearDown()

    def client_for(self, port):
        return Client(self.sim.channel(port), Response)

    def post_as(self, client, path, **fields):
        csrf = client.get('/api/session').json['csrf_token']
        return client.post(path, data=dict(fields, csrf_token=csrf))

    def test_teacher_can_publish_and_collect(self):
        self.login('teacher')
        self.assertEqual(self.client.get('/api/meetings/new').status_code, 200)
        self.assertEqual(self.client.get('/api/meetings/collect').status_code, 200)
        self.create_past_meeting()
        row = get_db().execute('SELECT * FROM meetings ORDER BY id DESC LIMIT 1').fetchone()
        self.assertEqual(row['organizer_id'], 1)
        self.assertEqual(row['status'], 'published')
        self.login('student')
        self.assertEqual(self.client.get('/api/meetings/new').status_code, 403)
        self.assertEqual(self.client.get('/api/meetings/collect').status_code, 403)

    def test_empty_first_teacher_and_independent_sessions(self):
        teacher, student = self.client_for(5011), self.client_for(5013)
        self.assertTrue(teacher.get('/api/register').json['data']['needs_setup'])
        self.assertEqual(self.post_as(teacher, '/register', group_name='从零课题组',
            username='first_teacher', name='首位导师', password='Demo12345!', confirm_password='Demo12345!').status_code, 302)
        self.assertEqual(self.post_as(teacher, '/login', username='first_teacher', password='Demo12345!').status_code, 302)
        self.assertEqual(teacher.get('/api/session').json['user']['role'], 'teacher')
        self.assertIsNone(student.get('/api/session').json['user'])
        restored = SimulationWorkspace(self.sim.directory)
        self.assertFalse(Client(restored.channel(5012), Response).get('/api/register').json['data']['needs_setup'])

    def test_reset_reuses_database_clears_attachments_and_invalidates_cookies(self):
        self.sim.reset('demo')
        names = {5011:'teacher', 5012:'20260001', 5013:'20260002'}
        clients = {port:self.client_for(port) for port in names}
        for port, client in clients.items():
            self.assertEqual(self.post_as(client, '/login', username=names[port], password='Demo12345!' if port == 5011 else '123456').status_code, 302)
            self.assertIsNotNone(client.get('/api/session').json['user'])
        old = self.sim.record.copy()
        upload=self.sim.directory/old['database']/'attachments'/'test.txt'
        upload.write_text('owned simulation attachment',encoding='utf-8')
        # A different channel's signed cookie cannot log in the student window.
        other = self.client_for(5013)
        cookie = clients[5011].get_cookie('groupmeet_sim_5011')
        other.set_cookie('groupmeet_sim_5011', cookie.value)
        self.assertIsNone(other.get('/api/session').json['user'])
        self.sim.reset('empty')
        self.assertFalse(upload.exists())
        self.assertEqual(len(list(self.sim.directory.glob('groupmeet_sim_*'))),1)
        self.assertEqual(self.sim.record['database'], old['database'])
        for client in clients.values():
            self.assertIsNone(client.get('/api/session').json['user'])
            self.assertEqual(client.get('/api/meetings').status_code, 401)
            self.assertTrue(client.get('/api/register').json['data']['needs_setup'])
        from groupmeet.db import connect
        connection = connect(dict(self.sim.admin, database=old['database']))
        with connection.cursor() as c:
            c.execute('SELECT COUNT(*) n FROM users')
            self.assertEqual(c.fetchone()['n'], 0)
        connection.close()
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM users').fetchone()[0], 3)

    def test_reset_requires_local_console_and_csrf_confirmation(self):
        console = self.sim.console().test_client()
        base='http://127.0.0.1:5010'
        old = self.sim.record.copy()
        self.assertEqual(console.get('/', base_url=base).status_code, 200)
        self.assertEqual(console.post('/reset', base_url=base, data={'mode':'empty'}).status_code, 400)
        self.assertEqual(console.post('/reset', base_url=base, data={'token':self.sim.token,'mode':'demo'}).status_code, 400)
        self.assertEqual(console.post('/reset', base_url='http://evil.example:5010', data={'token':self.sim.token,'mode':'demo','confirmed':'yes'}).status_code, 403)
        self.assertEqual(console.get('/', base_url=base, environ_overrides={'REMOTE_ADDR':'192.0.2.1'}).status_code, 403)
        self.assertEqual(self.sim.record, old)
        self.assertEqual(console.post('/reset', base_url=base, data={'token':self.sim.token,'mode':'demo','confirmed':'yes'}).status_code, 302)
        self.assertEqual(self.sim.record['mode'], 'demo')
        self.assertNotIn(old['secret'].encode(), console.get('/',base_url=base).data)
        self.assertEqual(self.post('/reset').status_code, 404)
        record=dict(self.sim.record,database='groupmeet')
        with self.assertRaises(ValueError): self.sim.install(record)

    def test_failed_reset_blocks_partial_data_and_can_retry_same_database(self):
        from unittest.mock import patch
        name=self.sim.record['database']
        with patch('tools.simulation.seed_demo',side_effect=RuntimeError('injected reset failure')):
            with self.assertRaises(RuntimeError):self.sim.reset('demo')
        self.assertFalse(self.sim.ready)
        self.assertEqual(self.client_for(5011).get('/api/session').status_code,503)
        restored=SimulationWorkspace(self.sim.directory)
        self.assertFalse(restored.ready)
        restored.reset('demo')
        self.assertTrue(restored.ready)
        self.assertEqual(restored.record['database'],name)
        self.assertEqual(len(list(self.sim.directory.glob('groupmeet_sim_*'))),1)
