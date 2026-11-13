import io
import json
from datetime import datetime,timedelta
from unittest.mock import patch
from groupmeet import now
from groupmeet.db import get_db
from tests.test_workflow import MySQLWorkflowFixture,pptx


class CompleteReleaseTests(MySQLWorkflowFixture):
    def reference(self,kind='read',notes='第一次阅读'):
        return dict(title='测试文献',authors='作者',publication_year='2025',doi='10.1000/test',source_url='https://example.org/paper',record_type=kind,read_date='2026-01-01',reading_notes=notes)

    def test_literature_atomic_validation_visibility_lock_and_history(self):
        self.login('organizer');mid=self.create_past_meeting()
        self.login('student')
        bad=self.reference();bad['reading_notes']=''
        self.assertEqual(self.post(f'/meetings/{mid}/report',title='进展',progress='实验',literature=json.dumps([bad]),ppt=(pptx(),'a.pptx')).status_code,400)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM reports WHERE meeting_id=%s',(mid,)).fetchone()[0],0)
        refs=[self.reference(),self.reference('background','不应算已读')]
        self.assertEqual(self.post(f'/meetings/{mid}/report',title='进展',progress='实验',literature=json.dumps(refs)).status_code,302)
        rid=get_db().execute('SELECT id FROM reports WHERE meeting_id=%s',(mid,)).fetchone()[0]
        data=self.client.get(f'/api/reports/{rid}').get_json()['data']
        self.assertEqual(len(data['literature']),2)
        self.assertEqual(data['literature'][1]['reading_notes'],'')
        self.login('organizer')
        self.assertEqual(self.client.get(f'/api/reports/{rid}').status_code,403)
        get_db().execute('UPDATE reports SET shared=1 WHERE id=%s',(rid,))
        self.assertEqual(len(self.client.get(f'/api/reports/{rid}').get_json()['data']['literature']),2)
        self.post(f'/meetings/{mid}/end')
        self.login('student')
        self.assertEqual(self.post(f'/meetings/{mid}/report',title='改',progress='改',literature='[]').status_code,409)
        self.assertEqual(self.post('/meetings/2/report',title='再次讨论',progress='新实验',literature=json.dumps([self.reference(notes='第二次阅读')])).status_code,302)
        history=self.client.get('/api/history').get_json()['data']['literature']
        self.assertEqual(len(history),3)
        self.assertIn('第一次阅读',[l['reading_notes'] for l in history]);self.assertIn('第二次阅读',[l['reading_notes'] for l in history])
        self.login('teacher');self.post(f'/reports/{rid}/comments',body='补充')
        self.assertEqual(len(self.client.get(f'/api/reports/{rid}').get_json()['data']['literature']),2)

    def config(self):
        base=datetime.fromisoformat(now())
        day=(base+timedelta(days=3)).date().isoformat()
        return dict(title='排期组会',location='302',duration_minutes='60',deadline=(base+timedelta(days=1)).isoformat(timespec='minutes'),ranges=json.dumps([dict(date=day,start='14:00',end='17:00')]),invited=['1','2','3'],required=['1','3'],reporter=['3'],ppt_required=['3'])

    def create_collection(self):
        self.login('organizer');cfg=self.config();cfg.update(guest_name=['排期专家'],guest_affiliation=['外校'])
        self.assertEqual(self.post('/meetings/collect',**cfg).status_code,302)
        mid=get_db().execute('SELECT MAX(id) FROM meetings').fetchone()[0]
        data=self.client.get(f'/api/meetings/{mid}/schedule').get_json()['data']
        self.assertEqual(self.client.get(f'/api/meetings/{mid}').get_json()['data']['guests'][0]['name'],'排期专家')
        return mid,cfg,data['round']['id'],next(iter(data['slots']))

    def test_collection_unknown_conflict_and_recomputed_publication(self):
        mid,cfg,version,day=self.create_collection()
        initial=self.client.get(f'/api/meetings/{mid}/schedule').get_json()['data']
        self.assertFalse(initial['result']['formal']);self.assertEqual(len(initial['result']['coordination']),3)
        for account in ['teacher','organizer','student']:
            self.login(account)
            self.assertEqual(self.post(f'/meetings/{mid}/availability',round_id=str(version),free_slots=json.dumps({day:['14:00','14:30']})).status_code,302)
        self.login('organizer')
        result=self.client.get(f'/api/meetings/{mid}/schedule').get_json()['data']
        self.assertTrue(result['can_publish']);self.assertEqual(result['result']['formal'][0]['available_count'],3)
        self.assertEqual(self.post(f'/meetings/{mid}/publish-candidate',round_id=str(version),date=day,start='15:00',confirmed='yes').status_code,409)
        self.assertEqual(self.post(f'/meetings/{mid}/publish-candidate',round_id=str(version),date=day,start='14:00',confirmed='yes').status_code,302)
        self.assertEqual(get_db().execute('SELECT schedule_source FROM meetings WHERE id=%s',(mid,)).fetchone()[0],'scheduled')
        self.assertEqual(self.post(f'/meetings/{mid}/availability',round_id=str(version),free_slots='{}').status_code,409)

    def test_round_reset_deadline_nonmember_and_old_answer_rejection(self):
        mid,cfg,version,day=self.create_collection()
        self.post(f'/meetings/{mid}/availability',round_id=str(version),free_slots='{}')
        self.assertEqual(self.post(f'/meetings/{mid}/round',round_id=str(version),**cfg).status_code,302)
        current=self.client.get(f'/api/meetings/{mid}/schedule').get_json()['data']
        self.assertEqual(current['submitted'],0)
        self.assertEqual(self.post(f'/meetings/{mid}/availability',round_id=str(version),free_slots='{}').status_code,409)
        current_id=current['round']['id']
        self.assertEqual(self.post(f'/meetings/{mid}/availability',round_id=str(current_id),free_slots=json.dumps({day:['13:00']})).status_code,400)
        get_db().execute("UPDATE availability_rounds SET deadline='2020-01-01' WHERE id=%s",(current_id,))
        self.assertEqual(self.post(f'/meetings/{mid}/availability',round_id=str(current_id),free_slots='{}').status_code,409)
        self.assertEqual(self.post(f'/meetings/{mid}/publish-candidate',round_id=str(current_id),date=day,start='14:00',confirmed='yes').status_code,409)

    def test_reschedule_preserves_old_leave_and_current_revision(self):
        self.login('student')
        self.assertEqual(self.post('/meetings/2/leave',schedule_revision='1',action='apply',reason='私人说明').status_code,302)
        self.login('organizer')
        before=self.client.get('/api/meetings/2/affairs').get_json()['data']['leaves'][0]
        self.assertEqual(before['reason'],'')
        start=(datetime.fromisoformat(now())+timedelta(days=5)).replace(hour=14,minute=0,second=0)
        self.assertEqual(self.post('/meetings/2/reschedule',schedule_revision='1',start_at=start.isoformat(),end_at=(start+timedelta(hours=1)).isoformat(),reason='协调',confirmed='yes').status_code,302)
        self.assertEqual(get_db().execute('SELECT schedule_revision FROM meetings WHERE id=2').fetchone()[0],2)
        self.assertEqual(get_db().execute('SELECT schedule_revision FROM leaves').fetchone()[0],1)
        self.login('student')
        self.assertEqual(self.post('/meetings/2/leave',schedule_revision='1',action='apply',reason='旧页').status_code,409)
        self.assertEqual(self.post('/meetings/2/leave',schedule_revision='2',action='apply',reason='新时间').status_code,302)
        self.assertEqual(get_db().execute('SELECT COUNT(*) FROM leaves').fetchone()[0],2)
        self.login('organizer')
        self.assertEqual(self.post('/meetings/2/leaves/2/review',schedule_revision='2',decision='approved').status_code,403)

    def test_attendance_archive_corrections_photos_and_handover(self):
        self.login('organizer');mid=self.create_past_meeting();self.post(f'/meetings/{mid}/end')
        self.assertEqual(self.post(f'/meetings/{mid}/archive',schedule_revision='1',confirmed='yes').status_code,409)
        self.login('teacher')
        self.assertEqual(self.post(f'/meetings/{mid}/corrections',schedule_revision='1',user_id='3',target='leave',value='1',reason='会前已经口头准假').status_code,302)
        self.post('/students/3/manage',action='grant_organizer')
        self.assertEqual(self.post(f'/meetings/{mid}/handover',organizer_id='3',reason='轮值').status_code,302)
        self.login('organizer')
        self.assertEqual(self.post(f'/meetings/{mid}/notes',body='旧负责人').status_code,403)
        self.login('student')
        self.assertEqual(self.post(f'/meetings/{mid}/notes',body='会议纪要').status_code,302)
        self.assertEqual(self.post(f'/meetings/{mid}/photos',photo=(io.BytesIO(b'\x89PNG\r\n\x1a\nphoto'),'纪要.png')).status_code,302)
        for uid,arrived in [(1,'0'),(2,'1'),(3,'0')]:
            self.assertEqual(self.post(f'/meetings/{mid}/attendance',schedule_revision='1',user_id=str(uid),arrived=arrived).status_code,302)
        data=self.client.get(f'/api/meetings/{mid}/affairs').get_json()['data']
        self.assertEqual(data['counts'],dict(present=1,excused=1,absent=1,unchecked=0))
        self.assertEqual(self.post(f'/meetings/{mid}/archive',schedule_revision='1',confirmed='yes').status_code,302)
        self.assertEqual(self.post(f'/meetings/{mid}/notes',body='不能改').status_code,409)
        self.assertEqual(self.post(f'/meetings/{mid}/corrections',schedule_revision='1',user_id='3',target='arrival',value='1',reason='学生越权').status_code,403)
        self.login('teacher')
        self.post(f'/meetings/{mid}/corrections',schedule_revision='1',user_id='3',target='arrival',value='1',reason='补正实到')
        data=self.client.get(f'/api/meetings/{mid}/affairs').get_json()['data']
        self.assertEqual(data['counts']['present'],2)
        self.assertEqual(json.loads(data['archive']['snapshot_json'])['counts']['present'],1)
        self.assertTrue(data['materials'][0]['missing'])
