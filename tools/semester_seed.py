"""Fictional six-month research group. Only seed an empty, owned simulation database."""
import io
import json
import re
import struct
import zipfile
import zlib
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4
from xml.sax.saxutils import escape
from xml.etree import ElementTree as ET
from copy import deepcopy

from flask import current_app
from werkzeug.security import generate_password_hash

from groupmeet import now
from groupmeet.db import get_db, transaction
from groupmeet.academics import CS,sample

TEACHERS = [('kongzi','孔子','primary','教授'), ('yanhui','颜回','assistant','副教授'),
            ('zengshen','曾参','assistant','副教授'), ('mengke','孟轲','assistant','讲师'), ('xunkuang','荀况','assistant','讲师')]
DOCTORS = '曾皙 仲由 子贡 子夏 子游 冉求 宰予 樊迟 公西赤'.split()
MASTERS = '林知远 许闻舟 沈书宁 陈思齐 苏明理 周怀瑾 顾清和 叶知秋 何景行 方亦文 江予安 宋知行 程思源 陆星河 许静言 罗承志 邵若初 赵文谦 唐逸尘 夏云舒 高致远 郑知新 徐立言 白书航'.split()
BACHELORS = '李沐阳 王思远 黄语桐 刘嘉宁 吴景明 谢知微 韩清越 袁思诚 彭望舒 丁子衿'.split()
TOPICS = ['小样本分类的对照实验','知识图谱的数据质量评估','多模态检索的误差分析','模型压缩与部署测试',
          '实验数据版本管理','科研协作流程的可追溯性','中文文本分类的消融实验','组会排期算法的效果分析']


def dump(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'))


def stamp(value):
    return value.isoformat(timespec='seconds')


def busy_examples(base):
    """Append clearly marked fictional schedules; never alter existing personal records."""
    db=get_db();ay=base.year if base.month>=9 else base.year-1
    first=f'{ay}-09-01';last=f'{ay+1}-01-31'
    if 2<=base.month<=7:first,last=f'{base.year}-02-01',f'{base.year}-07-31'
    created=0
    rows=db.execute("SELECT * FROM users WHERE account_status='active' ORDER BY id").fetchall()
    for i,user in enumerate(rows):
        examples=[]
        if user['role']=='teacher' or user['study_level']=='本科生' or user['entry_year']==ay:
            examples.append(dict(kind='course',title='[模拟] '+('教学授课' if user['role']=='teacher' else '学期课程'),repeat_weekly=1,weekday=i%5,start_at=first+'T08:00:00',end_at=last+'T09:40:00'))
        if user['username']=='kongzi' or user['username']==f'{ay}2001':
            at=(base+timedelta(days=2 if user['role']=='teacher' else 3)).replace(hour=14,minute=0,second=0)
            examples.append(dict(kind='travel',title='[模拟] 校外学术交流',repeat_weekly=0,weekday=None,start_at=stamp(at),end_at=stamp(at+timedelta(hours=2))))
        for row in examples:
            if db.execute('SELECT id FROM busy_periods WHERE user_id=%s AND title=%s AND start_at=%s AND end_at=%s',(user['id'],row['title'],row['start_at'],row['end_at'])).fetchone():continue
            db.execute('INSERT INTO busy_periods (user_id,kind,title,repeat_weekly,weekday,start_at,end_at,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)',(user['id'],*[row[k] for k in ('kind','title','repeat_weekly','weekday','start_at','end_at')],stamp(base),stamp(base)))
            created+=1
    return created


def presentation(lines):
    """Small genuine OOXML deck with a master, blank layout and editable text."""
    ns='http://schemas.openxmlformats.org'
    a=ns+'/drawingml/2006/main';p=ns+'/presentationml/2006/main';r=ns+'/officeDocument/2006/relationships'
    relns=ns+'/package/2006/relationships'
    tree='<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
    def rels(items):
        return '<Relationships xmlns="'+relns+'">'+''.join(f'<Relationship Id="{i}" Type="{r}/{t}" Target="{target}"/>' for i,t,target in items)+'</Relationships>'
    files={
        '_rels/.rels':rels([('rId1','officeDocument','ppt/presentation.xml')]),
        'ppt/presentation.xml':f'<p:presentation xmlns:a="{a}" xmlns:p="{p}" xmlns:r="{r}"><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>'+''.join(f'<p:sldId id="{256+i}" r:id="rId{i+2}"/>' for i in range(3))+'</p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>',
        'ppt/_rels/presentation.xml.rels':rels([('rId1','slideMaster','slideMasters/slideMaster1.xml')]+[(f'rId{i+2}','slide',f'slides/slide{i+1}.xml') for i in range(3)]),
        'ppt/slideMasters/slideMaster1.xml':f'<p:sldMaster xmlns:a="{a}" xmlns:p="{p}" xmlns:r="{r}"><p:cSld><p:spTree>{tree}</p:spTree></p:cSld><p:clrMap accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" bg1="lt1" bg2="lt2" folHlink="folHlink" hlink="hlink" tx1="dk1" tx2="dk2"/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>',
        'ppt/slideMasters/_rels/slideMaster1.xml.rels':rels([('rId1','slideLayout','../slideLayouts/slideLayout1.xml'),('rId2','theme','../theme/theme1.xml')]),
        'ppt/slideLayouts/slideLayout1.xml':f'<p:sldLayout xmlns:a="{a}" xmlns:p="{p}" type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>{tree}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>',
        'ppt/slideLayouts/_rels/slideLayout1.xml.rels':rels([('rId1','slideMaster','../slideMasters/slideMaster1.xml')]),
    }
    colors={'dk1':'282828','lt1':'FFFFFF','dk2':'444444','lt2':'FFFFFF','accent1':'842128','accent2':'555555','accent3':'666666','accent4':'777777','accent5':'888888','accent6':'999999','hlink':'842128','folHlink':'555555'}
    files['ppt/theme/theme1.xml']=f'<a:theme xmlns:a="{a}" name="Research"><a:themeElements><a:clrScheme name="Research">'+''.join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k,v in colors.items())+'</a:clrScheme><a:fontScheme name="Research"><a:majorFont><a:latin typeface="Arial"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface="Arial"/></a:majorFont><a:minorFont><a:latin typeface="Arial"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface="Arial"/></a:minorFont></a:fontScheme><a:fmtScheme name="Research"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst><a:lnStyleLst><a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst><a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst><a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>'
    for i,body in enumerate([[lines[0],'孔子课题组 · 虚构模拟资料',lines[1]],['阶段进展',lines[2],'所有数据仅用于课程项目演示'],['问题与计划',lines[3],'补充对照实验，下一次组会回查']],1):
        texts=''.join('<a:p><a:r><a:rPr lang="zh-CN" sz="'+('3000' if n==0 else '2000')+'"><a:solidFill><a:srgbClr val="'+('842128' if n==0 else '282828')+'"/></a:solidFill><a:latin typeface="Arial"/><a:ea typeface="Microsoft YaHei"/></a:rPr><a:t>'+escape(t)+'</a:t></a:r><a:endParaRPr lang="zh-CN"/></a:p>' for n,t in enumerate(body))
        files[f'ppt/slides/slide{i}.xml']=f'<p:sld xmlns:a="{a}" xmlns:p="{p}" xmlns:r="{r}"><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>{tree}<p:sp><p:nvSpPr><p:cNvPr id="2" name="Report"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="650000" y="700000"/><a:ext cx="10800000" cy="5300000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom><a:noFill/></p:spPr><p:txBody><a:bodyPr wrap="square"/><a:lstStyle/>{texts}</p:txBody></p:sp></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>'
        files[f'ppt/slides/_rels/slide{i}.xml.rels']=rels([('rId1','slideLayout','../slideLayouts/slideLayout1.xml')])
    types=[('/ppt/presentation.xml','presentation'),('/ppt/slideMasters/slideMaster1.xml','slideMaster'),('/ppt/slideLayouts/slideLayout1.xml','slideLayout')]+[(f'/ppt/slides/slide{i}.xml','slide') for i in range(1,4)]
    files['[Content_Types].xml']=f'<Types xmlns="{ns}/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+''.join(f'<Override PartName="{path}" ContentType="application/vnd.openxmlformats-officedocument.presentationml.{kind}+xml"/>' for path,kind in types)+'<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/></Types>'
    # Office's theme schema requires at least three styles in each list.
    theme=ET.fromstring(files['ppt/theme/theme1.xml'])
    for tag in ('fillStyleLst','lnStyleLst','effectStyleLst','bgFillStyleLst'):
        styles=theme.find('.//{'+a+'}'+tag)
        while len(styles)<3:styles.append(deepcopy(styles[0]))
    files['ppt/theme/theme1.xml']=ET.tostring(theme,encoding='unicode')
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as archive:
        for path,text in files.items():archive.writestr(path,'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'+text)
    return stream.getvalue()


def result_pdf(number):
    content=f'BT /F1 18 Tf 60 760 Td (SIMULATED RESEARCH RESULT {number}) Tj 0 -40 Td /F1 12 Tf (Fictional data for course project testing only.) Tj 0 -24 Td (Baseline: 0.81; Experiment: 0.85; Review next meeting.) Tj ET'.encode('ascii')
    objects=[b'<< /Type /Catalog /Pages 2 0 R >>',b'<< /Type /Pages /Kids [3 0 R] /Count 1 >>',b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Length '+str(len(content)).encode()+b' >>\nstream\n'+content+b'\nendstream']
    output=bytearray(b'%PDF-1.4\n');offsets=[0]
    for i,obj in enumerate(objects,1):offsets.append(len(output));output+=str(i).encode()+b' 0 obj\n'+obj+b'\nendobj\n'
    start=len(output);output+=b'xref\n0 6\n0000000000 65535 f \n'+b''.join(f'{n:010} 00000 n \n'.encode() for n in offsets[1:])+f'trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF'.encode()
    return bytes(output)


def illustration():
    def chunk(tag,data):return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data)&0xffffffff)
    raw=bytearray()
    for y in range(360):
        raw.append(0)
        for x in range(640):
            line=abs(y-(290-x//3))<3 and 55<x<595
            grid=(x%100==0 or y%60==0) and 40<x<610 and 25<y<320
            raw.extend((132,33,40) if line else (220,220,220) if grid else (255,255,255))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',640,360,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(bytes(raw)))+chunk(b'IEND',b'')


def seed_semester(anchor=None):
    db=get_db();name=db.execute('SELECT DATABASE()').fetchone()[0]
    if not re.fullmatch(r'groupmeet_sim_[0-9a-f]{32}',name) or db.execute('SELECT COUNT(*) FROM users').fetchone()[0]:
        raise ValueError('半年示例只能写入空的独立模拟库。')
    if db.execute("SELECT AUTO_INCREMENT FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s AND TABLE_NAME='users'",(name,)).fetchone()[0] not in (None,1):
        raise ValueError('请从模拟控制台重置后生成，不能写入曾删除过账户的残留库。')
    base=datetime.fromisoformat(anchor or now()).replace(hour=0,minute=0,second=0,microsecond=0)
    ay=base.year-int(base.month<9)
    folder=Path(current_app.config['UPLOAD_FOLDER']).resolve();folder.mkdir(parents=True,exist_ok=True)
    created=[];cases={};students=[];teachers=[];reports=[];task_rows=[]
    def add(table,**row):
        return db.execute('INSERT INTO '+table+' ('+','.join(row)+') VALUES ('+','.join(['%s']*len(row))+')',tuple(row.values())).lastrowid
    def file(content,ext,original,at,**links):
        stored=uuid4().hex+ext;target=folder/stored
        with target.open('xb') as stream:stream.write(content)
        created.append(target)
        return add('attachments',**links,stored_name=stored,original_name=original,size_bytes=len(content),created_at=stamp(at))
    def update(tid,uid,kind,at,body,**extra):
        return add('task_updates',task_id=tid,author_id=uid,kind=kind,body=body,created_at=stamp(at),**extra)
    def leave(mid,uid,status,at,rev=1,source='student_application'):
        return add('leaves',meeting_id=mid,schedule_revision=rev,user_id=uid,status=status,source=source,
                   reason='参加线下学术交流，已提前说明行程。',teacher_note='已核对行程，请会后补看共享材料。' if status=='approved' else '',
                   reviewer_id=1 if status in {'approved','rejected'} else None,created_at=stamp(at),updated_at=stamp(at+timedelta(hours=2)))
    try:
        with transaction():
            thash=generate_password_hash('Demo12345!');shash=generate_password_hash('123456')
            for username,person,kind,title in TEACHERS:
                uid=add('users',username=username,name=person,password_hash=thash,role='teacher',mentor_type=kind,academic_title=title,college=CS)
                teachers.append(uid)
            add('registration_settings',id=1,enabled=1,group_name='孔子课题组（虚构半年模拟）',invite_code='KONGZI-DEMO-2026',updated_by=1,updated_at=stamp(base-timedelta(days=180)))
            for level,names in [('博士',DOCTORS),('硕士',MASTERS),('本科生',BACHELORS)]:
                for i,person in enumerate(names):
                    year=ay-(i%4 if level!='硕士' else i%3)
                    no=f'{year}{dict(博士=1,硕士=2,本科生=3)[level]}{i+1:03}'
                    status='graduated' if level=='硕士' and i==23 else 'withdrawn' if level=='本科生' and i==9 else 'active'
                    uid=add('users',username=no,student_no=no,name=person,password_hash=shash,role='student',entry_year=year,study_level=level,account_status=status,is_organizer=0,**sample(level,i))
                    students.append(dict(id=uid,name=person,username=no,level=level,status=status,index=i,entry_year=year))
            direction_names=['智能算法与模型评估','知识组织与信息检索','科研软件与协作系统']
            direction_ids=[add('research_directions',name=n,description='孔子课题组虚构方向；以固定成员开展阶段汇报。',created_at=stamp(base-timedelta(days=180))) for n in direction_names]
            direction_for={}
            for person in students:
                did=direction_ids[person['index']%3];direction_for[person['id']]=did
                db.execute('UPDATE users SET direction_id=%s WHERE id=%s',(did,person['id']))
            for i,uid in enumerate(teachers[1:]):
                direction_for[uid]=direction_ids[i%3]
                db.execute('UPDATE users SET direction_id=%s WHERE id=%s',(direction_ids[i%3],uid))
            masters=[s for s in students if s['level']=='硕士' and s['status']=='active'];doctors=[s for s in students if s['level']=='博士']
            for i,s in enumerate(masters):
                if i%5!=4:
                    mentor=teachers[1+(i//2)%4] if i%2==0 else doctors[i%3]['id']
                    add('student_mentors',student_id=s['id'],mentor_id=mentor,assigned_by=1,updated_at=stamp(base-timedelta(days=150)))
            # Give the highlighted student a doctoral mentor and keep another master's student unassigned.
            db.execute('UPDATE student_mentors SET mentor_id=%s WHERE student_id=%s',(doctors[0]['id'],masters[0]['id']))
            cases.update(doctoral_mentor=doctors[0]['id'],student=masters[0]['id'],unassigned_student=masters[4]['id'])
            active=[s for s in students if s['status']=='active']; historical=[]
            for index in range(78):
                at=(base-timedelta(days=2+7*(25-index//3))).replace(hour=14)
                did=direction_ids[index%3]
                organizer=1 if index%9==0 else next(uid for uid in teachers[1:] if direction_for[uid]==did) if index%3==1 else doctors[index%3]['id']
                archived=index<76
                mid=add('meetings',title=f'第{index+1:02}次组会 · {TOPICS[index%8]}',location='科研楼302讨论室' if index%3 else '科研楼210研讨室',organizer_id=organizer,direction_id=did,status='ended',start_at=stamp(at),end_at=stamp(at+timedelta(minutes=90)),schedule_source='scheduled' if index%3==0 else 'manual',schedule_revision=2 if index%7==3 else 1,created_at=stamp(at-timedelta(days=5)))
                rev=2 if index%7==3 else 1
                pool=[s for s in (students if index//3<12 else active) if direction_for[s['id']]==did and s['level']!='本科生']
                presenters=[pool[(index*3+j)%len(pool)] for j in range(4)]
                if index>=75:presenters=[s for s in pool if s['level']=='硕士'][:2]+[s for s in pool if s['level']=='博士'][:1]
                participants=sorted(set([next(u for u in teachers[1:] if direction_for[u]==did)]+[s['id'] for s in pool]+[organizer]+([1] if index%12==0 else [])))
                for uid in participants:add('invitations',meeting_id=mid,user_id=uid,required=int(uid==organizer or uid in [s['id'] for s in presenters]),reporter=int(uid in [s['id'] for s in presenters]),ppt_required=int(uid in [s['id'] for s in presenters]))
                if rev==2:
                    old=at-timedelta(hours=1)
                    add('meeting_audit',meeting_id=mid,kind='schedule',old_json=dump(dict(start_at=stamp(old),end_at=stamp(old+timedelta(minutes=90)),revision=1)),new_json=dump(dict(start_at=stamp(at),end_at=stamp(at+timedelta(minutes=90)),revision=2)),reason='导师临时教学安排，已协调必到人员并改期。',operator_id=organizer,created_at=stamp(at-timedelta(days=2)))
                    leave(mid,pool[2]['id'],'approved',at-timedelta(days=4),rev=1)
                if index%3==0:
                    ranges=[dict(date=at.date().isoformat(),start='14:00',end='17:00')]
                    rnd=add('availability_rounds',meeting_id=mid,ranges_json=dump(ranges),duration_minutes=90,deadline=stamp(at-timedelta(days=3)),created_at=stamp(at-timedelta(days=5)))
                    for uid in participants:add('availability_answers',round_id=rnd,user_id=uid,free_json=dump({at.date().isoformat():['14:00','14:30','15:00','15:30','16:00','16:30']}),submitted_at=stamp(at-timedelta(days=4)))
                if index==8:correction_targets=(pool[-3]['id'],pool[-5]['id'])
                excused=pool[-2]['id'];absent=pool[-3]['id'] if index%4==0 else None
                leave(mid,excused,'approved',at-timedelta(days=2),rev)
                if index%4==0:leave(mid,pool[-4]['id'],'rejected',at-timedelta(days=2),rev)
                for uid in participants:
                    if index==77 and uid==pool[-1]['id']:continue  # A deliberately unchecked attendee before archive.
                    add('attendance',meeting_id=mid,schedule_revision=rev,user_id=uid,arrived=int(uid not in {excused,absent,pool[-5]['id'] if index==8 else None}),checked_by=organizer,checked_at=stamp(at+timedelta(hours=2)))
                if index==77:leave(mid,pool[-1]['id'],'pending',at-timedelta(days=1),rev)
                guest=None
                if index%6==0:guest=add('meeting_guests',meeting_id=mid,name='王明远（虚构专家）',affiliation='校外协作研究院（模拟单位）')
                for j,s in enumerate(presenters):
                    if (index in {5,53,77}) and j==3:continue
                    topic=TOPICS[(index+j)%8];submitted=at-timedelta(days=1,hours=-5)
                    rid=add('reports',meeting_id=mid,author_id=s['id'],title=f'{topic} · 第{index+1}轮进展',abstract='本轮对照上一场组会提出的问题，汇总实验结果和下一阶段安排。',progress=f'完成第{index+1}轮数据清理、两组对照和误差复核；结果均为课程演示用虚构数据。',problems='部分长尾样本的表现仍不稳定，需要扩大样本并复核标注。',next_plan='补充对照实验、完善论文段落，下一次组会回查验收结果。',shared=int(j==1 or (index+j)%3!=0),created_at=stamp(submitted),updated_at=stamp(submitted+timedelta(hours=1)))
                    reports.append((rid,s,at,mid))
                    if not (index in {9,71,77} and j==2):file(presentation([topic,s['name']+' · '+at.date().isoformat(),'已完成数据清理与两组对照实验。','长尾样本仍需补齐，安排下轮复核。']),'.pptx',f'{s["name"]}_第{index+1:02}次组会汇报.pptx',submitted,report_id=rid)
                    if (index+j)%4!=0:
                        add('report_literature',report_id=rid,title=f'{topic}的方法比较（虚构演示文献）',authors='模拟作者甲、模拟作者乙',publication_year=str(base.year),doi='',source_url='',record_type='read',read_date=(at-timedelta(days=2)).date().isoformat(),reading_notes='已读方法与实验部分。对照变量应保持一致，记录负面结果；本条是虚构测试文献，不用于学术引用。',created_at=stamp(submitted))
                    if j%2==0:add('report_literature',report_id=rid,title='科研协作的可追溯记录设计（虚构背景文献）',authors='模拟作者丙',publication_year=str(base.year-1),doi='',source_url='',record_type='background',read_date=None,reading_notes='',created_at=stamp(submitted))
                    guide=teachers[1+(index+j)%4]
                    cid=add('comments',report_id=rid,teacher_id=guide,body='对照设置基本完整。请补充样本分布与失败案例，结果中注明数据版本，下次组会回查。',after_archive=0,created_at=stamp(at+timedelta(hours=1,minutes=40)))
                    tid=add('tasks',comment_id=cid,owner_id=s['id'],title=f'第{index+1}轮：补充{topic[:8]}记录',requirement='提交参数表、结果对比和结论，附结果文件；教师确认后才算完成。',due_date=(at+timedelta(days=5)).date().isoformat(),status='done' if index<75 else ['review','active','pending','done'][j],created_at=stamp(at+timedelta(hours=2)))
                    status='done' if index<75 else ['review','active','pending','done'][j]
                    task_rows.append((tid,s,at,status))
                    if status!='pending':update(tid,s['id'],'start',at+timedelta(hours=3),'已开始核对样本和参数。')
                    if status in {'done','review'}:
                        first=update(tid,s['id'],'submit',at+timedelta(hours=6),'提交第一版对照结果，请老师核对。')
                        file(result_pdf(tid),'.pdf',f'对照结果_{tid}_初稿.pdf',at+timedelta(hours=6),update_id=first)
                        final=first
                        if (index+j)%5==0:
                            update(tid,guide,'return',at+timedelta(hours=8),'缺少参数说明，请补充后重新提交。',submission_id=first)
                            final=update(tid,s['id'],'submit',at+timedelta(hours=12),'已补齐参数说明和复现实验步骤，提交修订版。')
                            file(result_pdf(tid),'.pdf',f'对照结果_{tid}_修订.pdf',at+timedelta(hours=12),update_id=final)
                        if status=='done':update(tid,guide,'approve',at+timedelta(hours=16),'参数与结果已核对，通过验收；下一场汇报时回查。',submission_id=final)
                    elif status=='active':update(tid,s['id'],'progress',at+timedelta(hours=6),'已补齐部分样本，继续整理异常案例。')
                    if guest and j==0:add('report_feedback',report_id=rid,author_id=1,kind='expert',guest_id=guest,body='专家建议（代录）：增加跨数据集对照，先验证结论的适用边界。',created_at=stamp(at+timedelta(hours=1,minutes=20)))
                    if j==1 and s['id']!=doctors[0]['id']:add('report_feedback',report_id=rid,author_id=doctors[0]['id'],kind='peer',guest_id=None,body='师兄建议：按样本类型分层分析，避免平均值掩盖差异。',created_at=stamp(at+timedelta(hours=1,minutes=10)))
                add('meeting_notes',meeting_id=mid,body=f'第{index+1}次组会纪要（虚构）。\n1. 回查上次实验结果，已验收事项在历史中保留。\n2. 本轮讨论{TOPICS[index%8]}，教师已布置后续事项。\n3. 下次核对样本分布及论文修改。\n附件为模拟趋势示意图，非现场实拍。',operator_id=organizer,updated_at=stamp(at+timedelta(hours=3)))
                if index%4==0:
                    content=illustration();stored=uuid4().hex+'.png';target=folder/stored;target.write_bytes(content);created.append(target)
                    add('meeting_assets',meeting_id=mid,stored_name=stored,original_name=f'第{index+1}次组会_模拟示意图_非实拍.png',size_bytes=len(content),operator_id=organizer,created_at=stamp(at+timedelta(hours=3)))
                if archived:
                    from groupmeet.affairs import attendance_rows
                    from groupmeet.services import get_material_status,get_meeting
                    people,counts=attendance_rows(get_meeting(mid))
                    add('archive_records',meeting_id=mid,snapshot_json=dump(dict(schedule_revision=rev,attendance=people,counts=counts,materials=get_material_status(mid))),operator_id=organizer,created_at=stamp(at+timedelta(hours=4)))
                    db.execute("UPDATE meetings SET status='archived' WHERE id=%s",(mid,))
                historical.append(mid)
            cases.update(archive_missing=historical[5],ended_ready=historical[76],ended_pending=historical[77])
            # Corrections deliberately do not rewrite the frozen archive snapshot.
            mid=historical[8];target=correction_targets[0];at=base-timedelta(days=8)
            old=db.execute('SELECT arrived FROM attendance WHERE meeting_id=%s AND user_id=%s',(mid,target)).fetchone()
            db.execute('UPDATE attendance SET arrived=1,checked_by=1,checked_at=%s WHERE meeting_id=%s AND user_id=%s',(stamp(at),mid,target))
            add('attendance_corrections',meeting_id=mid,schedule_revision=1,user_id=target,target='arrival',old_json=dump(old),new_json=dump(dict(arrived=1)),reason='根据会后签到表核对，原到场记录漏记。',operator_id=1,created_at=stamp(at))
            other=correction_targets[1];leave(mid,other,'approved',at,source='teacher_record')
            add('attendance_corrections',meeting_id=mid,schedule_revision=1,user_id=other,target='leave',old_json='null',new_json=dump(dict(status='approved',teacher_note='补录会前口头准假')),reason='核对会前邮件后补录准假依据，与到场更正分开记录。',operator_id=1,created_at=stamp(at+timedelta(hours=1)))
            cases['archive_corrections']=mid
            archived_report=next(r for r in reports if r[3]==historical[71] and r[1]['level']=='硕士')
            cid=add('comments',report_id=archived_report[0],teacher_id=1,body='归档后补充：请将已完成的实验整理为论文初稿，不修改原汇报及PPT。',after_archive=1,created_at=stamp(base-timedelta(days=3)))
            add('tasks',comment_id=cid,owner_id=archived_report[1]['id'],title='归档后补充：整理投稿初稿',requirement='根据已验收实验整理方法与结果章节。',due_date=(base+timedelta(days=7)).date().isoformat(),status='pending',created_at=stamp(base-timedelta(days=3)))
            # Undergraduate guidance is separate from weekly graduate research meetings.
            def compact_archive(title,at,did,participants,presenters,chair,ppt=False,kind='direction'):
                mid=add('meetings',title=title,location='科研楼210研讨室',organizer_id=chair,direction_id=did,
                        meeting_type=kind,status='ended',start_at=stamp(at),end_at=stamp(at+timedelta(minutes=60)),created_at=stamp(at-timedelta(days=3)))
                for uid in sorted(set(participants)):
                    add('invitations',meeting_id=mid,user_id=uid,required=int(kind=='all' or uid==chair or uid in presenters),reporter=int(uid in presenters),ppt_required=int(ppt and uid in presenters))
                    add('attendance',meeting_id=mid,schedule_revision=1,user_id=uid,arrived=1,checked_by=chair,checked_at=stamp(at+timedelta(minutes=75)))
                for uid in presenters:
                    rid=add('reports',meeting_id=mid,author_id=uid,title=title+' · 阶段汇报',abstract='虚构教学演示',progress='汇报文献学习、课程基础与阶段课题进展。' if not ppt else '回顾阶段研究进度及下一阶段安排。',problems='需要继续整理文献与验证结果。',next_plan='按指导意见准备下一次交流。',shared=1,created_at=stamp(at-timedelta(days=1)),updated_at=stamp(at-timedelta(days=1)))
                    if ppt:file(presentation([title,'阶段总结（虚构）','回查已完成事项。','确认后续研究安排。']),'.pptx',str(uid)+'_阶段总结.pptx',at-timedelta(days=1),report_id=rid)
                    add('comments',report_id=rid,teacher_id=next(u for u in teachers[1:] if did is None or direction_for[u]==did),body='继续整理学习笔记与阶段结果，下次交流检查进展。',after_archive=0,created_at=stamp(at+timedelta(minutes=80)))
                people,counts=attendance_rows(get_meeting(mid))
                add('archive_records',meeting_id=mid,snapshot_json=dump(dict(schedule_revision=1,attendance=people,counts=counts,materials=get_material_status(mid))),operator_id=chair,created_at=stamp(at+timedelta(minutes=90)))
                db.execute("UPDATE meetings SET status='archived' WHERE id=%s",(mid,))
            for week in range(0,26,2):
                for j,did in enumerate(direction_ids):
                    members=[s['id'] for s in active if s['level']=='本科生' and direction_for[s['id']]==did]
                    chair=doctors[j]['id'];guide=next(u for u in teachers[1:] if direction_for[u]==did)
                    at=(base-timedelta(days=1+7*(25-week))).replace(hour=16)
                    compact_archive(f'本科生辅导 · {direction_names[j]} · 第{week//2+1}次',at,did,members+[chair,guide],members[:2],chair)
            for days in [90,10]:
                at=(base-timedelta(days=days)).replace(hour=10)
                compact_archive('全组大组会 · 阶段回顾',at,None,teachers+[s['id'] for s in active],
                                [masters[0]['id'],masters[1]['id'],doctors[0]['id'],next(s['id'] for s in active if s['level']=='本科生')],1,ppt=True,kind='all')
            # Link submissions to later reports only once those reports exist in the historical timeline.
            linked=0
            for tid,s,at,status in task_rows:
                later=next((r for r in reports if r[1]['id']==s['id'] and r[2]>at),None)
                submissions=db.execute("SELECT id FROM task_updates WHERE task_id=%s AND kind='submit'",(tid,)).fetchall()
                if linked<12 and status=='done' and later and len(submissions)==1:
                    submitted_at=later[2]-timedelta(hours=12)
                    db.execute("UPDATE task_updates SET related_report_id=%s,body=%s,created_at=%s WHERE id=%s",(later[0],'提交对照结果，并关联本人后续组会汇报用于回查。',stamp(submitted_at),submissions[0]['id']))
                    db.execute("UPDATE attachments SET created_at=%s WHERE update_id=%s",(stamp(submitted_at),submissions[0]['id']))
                    db.execute("UPDATE task_updates SET created_at=%s WHERE task_id=%s AND kind='approve'",(stamp(later[2]+timedelta(hours=2)),tid))
                    linked+=1
            for offset,label in [(2,'论文初稿讨论'),(5,'专家交流与成果进展'),(9,'本科生阶段汇报')]:
                at=(base+timedelta(days=offset)).replace(hour=14)
                did=direction_ids[{2:0,5:1,9:2}[offset]]
                organizer=next(uid for uid in teachers[1:] if direction_for[uid]==did) if offset==5 else doctors[2]['id'] if offset==9 else 1
                mid=add('meetings',title='待开组会 · '+label,location='科研楼302讨论室',organizer_id=organizer,direction_id=did,status='published',start_at=stamp(at),end_at=stamp(at+timedelta(minutes=90)),schedule_source='manual',schedule_revision=2 if offset==2 else 1,created_at=stamp(base-timedelta(days=4)))
                chosen=([s for s in masters if direction_for[s['id']]==did][:2]+[s for s in doctors if direction_for[s['id']]==did][:1]) if offset!=9 else [s for s in active if s['level']=='本科生' and direction_for[s['id']]==did][:4]
                for uid in sorted(set([u for u in teachers[1:] if direction_for[u]==did]+[s['id'] for s in active if direction_for[s['id']]==did and (s['level']=='本科生' if offset==9 else s['level']!='本科生')]+[organizer])):add('invitations',meeting_id=mid,user_id=uid,required=int(uid==organizer or uid in [s['id'] for s in chosen]),reporter=int(uid in [s['id'] for s in chosen]),ppt_required=int(uid in [s['id'] for s in chosen]))
                if offset==2:
                    leave(mid,chosen[1]['id'],'approved',base-timedelta(days=3),rev=1)
                    add('meeting_audit',meeting_id=mid,kind='schedule',old_json=dump(dict(start_at=stamp(at-timedelta(hours=1)),end_at=stamp(at+timedelta(minutes=30)),revision=1)),new_json=dump(dict(start_at=stamp(at),end_at=stamp(at+timedelta(minutes=90)),revision=2)),reason='协调教学安排后调整，旧请假仅作历史。',operator_id=1,created_at=stamp(base-timedelta(days=2)))
                    leave(mid,chosen[1]['id'],'pending',base-timedelta(days=1),rev=2)
                    cases['published_rescheduled']=mid
                if offset==5:
                    add('meeting_guests',meeting_id=mid,name='刘思远（虚构专家）',affiliation='校外联合实验室（模拟）')
                    add('meeting_audit',meeting_id=mid,kind='handover',old_json=dump(dict(organizer_id=1)),new_json=dump(dict(organizer_id=organizer)),reason='大导师外出，由教师小导师负责本场会务。',operator_id=1,created_at=stamp(base-timedelta(days=1)))
                    cases['published_expert']=mid
                s=chosen[0];rid=add('reports',meeting_id=mid,author_id=s['id'],title=label+' · 会前汇报',abstract='提交阶段工作，等待本次组会讨论。',progress='已整理实验表格与论文修改提纲。',problems='等待导师确认下一轮对照范围。',next_plan='组会后按意见继续处理。',shared=0,created_at=stamp(base-timedelta(hours=5)),updated_at=stamp(base-timedelta(hours=4)))
                file(presentation([label,s['name']+' · 会前材料','整理对照结果与论文提纲。','等待组会反馈后继续完善。']),'.pptx',s['name']+'_会前汇报.pptx',base-timedelta(hours=4),report_id=rid)
                if offset==2:cases['private_report']=rid
            # Three live rounds: formal candidates, conflicts, and required people not yet filled.
            for index,mode in enumerate(['formal','conflict','unfilled']):
                day=base+timedelta(days=12+index*2);date=day.date().isoformat();at=day.replace(hour=14)
                mid=add('meetings',title='排期演示 · '+dict(formal='正式候选可发布',conflict='必到冲突待协调',unfilled='必到人员未填写')[mode],location='科研楼302讨论室',organizer_id=doctors[0]['id'],direction_id=direction_ids[0],status='collecting',start_at=stamp(at),end_at=stamp(at+timedelta(hours=1)),schedule_source='scheduled',schedule_revision=1,created_at=stamp(base-timedelta(days=1)))
                invited=[1]+[u for u in teachers[1:] if direction_for[u]==direction_ids[0]]+[s['id'] for s in active if direction_for[s['id']]==direction_ids[0]]
                required={1,doctors[0]['id'],masters[0]['id']}
                for uid in invited:add('invitations',meeting_id=mid,user_id=uid,required=int(uid in required),reporter=int(uid==masters[0]['id']),ppt_required=int(uid==masters[0]['id']))
                ranges=[dict(date=date,start='14:00',end='17:00')]
                if mode=='unfilled':
                    add('availability_rounds',meeting_id=mid,ranges_json=dump([dict(date=date,start='14:00',end='16:00')]),duration_minutes=60,deadline=stamp(base+timedelta(days=1)),created_at=stamp(base-timedelta(days=2)))
                rnd=add('availability_rounds',meeting_id=mid,ranges_json=dump(ranges),duration_minutes=60,deadline=stamp(base+timedelta(days=2)),created_at=stamp(base-timedelta(hours=12)))
                for j,uid in enumerate(invited):
                    if mode=='unfilled' and uid in required-{1}:continue
                    free={date:['14:00','14:30','15:00','15:30','16:00','16:30']}
                    if mode=='conflict' and uid==masters[0]['id']:free={}
                    elif uid not in required and j%4==0:free={date:['15:00','15:30']}
                    add('availability_answers',round_id=rnd,user_id=uid,free_json=dump(free),submitted_at=stamp(base-timedelta(hours=6)))
                cases['schedule_'+mode]=mid
            for kind,title,offset in [('all','全组大组会 · 半年阶段总结',3),('cross','跨方向组会 · 算法与数据协作',5)]:
                dids=[] if kind=='all' else direction_ids[:2]
                participants=teachers+[s['id'] for s in active] if kind=='all' else [uid for uid,did in direction_for.items() if did in dids and uid in teachers+[s['id'] for s in active]]
                chair=1 if kind=='all' else doctors[0]['id'];at=(base+timedelta(days=offset)).replace(hour=14)
                mid=add('meetings',title=title,location='科研楼302讨论室',organizer_id=chair,status='published',start_at=stamp(at),end_at=stamp(at+timedelta(minutes=90)),created_at=stamp(base-timedelta(hours=8)),meeting_type=kind,direction_ids_json=dump(dids))
                presenters=[s['id'] for s in masters if s['id'] in participants][:3]
                for uid in participants:add('invitations',meeting_id=mid,user_id=uid,required=int(kind=='all' or uid==chair),reporter=int(uid in presenters),ppt_required=int(uid in presenters))
                cases['all_group' if kind=='all' else 'cross_group']=mid
            # Student-reported research outcomes, all explicitly fictional.
            for i,s in enumerate(students):
                statuses=['writing'] if s['level']=='本科生' else ['published','submitted','writing']
                for j,status in enumerate(statuses):
                    at=base-timedelta(days=15+i*2+j*12)
                    add('student_research',student_id=s['id'],kind='paper',status=status,title=f'{TOPICS[(i+j)%8]}：{s["name"]}的阶段研究（虚构）',venue='模拟学术期刊（非真实发表）' if status=='published' else '模拟会议（在投演示）' if status=='submitted' else '',reference_no='',record_date=at.date().isoformat() if status!='writing' else None,notes='仅用于课程项目演示，非真实论文或发表事实。',created_at=stamp(at),updated_at=stamp(at+timedelta(hours=1)))
                if i%3==0:
                    status=['applied','granted','drafting'][i//3%3];at=base-timedelta(days=40+i)
                    add('student_research',student_id=s['id'],kind='patent',status=status,title=f'一种科研数据追踪方法及装置（{s["name"]}，虚构专利）',venue='模拟申请单位',reference_no='DEMO-PATENT-'+str(i+1) if status!='drafting' else '',record_date=at.date().isoformat() if status!='drafting' else None,notes='虚构演示编号，无真实专利权。',created_at=stamp(at),updated_at=stamp(at))
        with transaction():
            busy_examples(base)
            from groupmeet.notifications import meeting_event
            meeting_event(db, cases['all_group'], 'published', '组会已发布', '全组大组会：请查看安排并准备汇报材料。')
        db.execute("""UPDATE meetings m JOIN users u ON u.id=m.organizer_id
            JOIN invitations i ON i.meeting_id=m.id AND i.user_id=u.id
            SET m.recorder_id=u.id WHERE m.status!='archived' AND u.role='student'
            AND u.study_level='博士' AND u.account_status='active'""")
        # Include confirmed student-recorded guidance in freshly generated fictional history.
        examples=db.execute("""SELECT c.*,r.meeting_id,m.organizer_id FROM comments c
            JOIN reports r ON r.id=c.report_id JOIN meetings m ON m.id=r.meeting_id
            JOIN users u ON u.id=m.organizer_id
            JOIN invitations i ON i.meeting_id=m.id AND i.user_id=c.teacher_id
            WHERE m.status='archived' AND u.role='student' AND u.study_level='博士'
            AND c.after_archive=0 ORDER BY c.id LIMIT 2""").fetchall()
        for example in examples:
            task=db.execute('SELECT title,requirement,due_date FROM tasks WHERE comment_id=%s ORDER BY id LIMIT 1',(example['id'],)).fetchone()
            recorded=stamp(datetime.fromisoformat(example['created_at'])-timedelta(minutes=5))
            history=[dict(action='submit',version=1,operator_id=example['organizer_id'],at=recorded,
                          teacher_id=example['teacher_id'],body=example['body'],task_title=task['title'] if task else '',
                          requirement=task['requirement'] if task else '',due_date=task['due_date'] if task else None),
                     dict(action='confirm',version=1,operator_id=example['teacher_id'],at=example['created_at'],review_note='')]
            add('recorded_guidance',meeting_id=example['meeting_id'],report_id=example['report_id'],
                teacher_id=example['teacher_id'],recorded_by=example['organizer_id'],body=example['body'],
                task_title=task['title'] if task else '',requirement=task['requirement'] if task else '',
                due_date=task['due_date'] if task else None,status='confirmed',version=1,review_note='',
                comment_id=example['id'],created_at=recorded,updated_at=example['created_at'],
                confirmed_at=example['created_at'],history_json=dump(history))
            db.execute('UPDATE meetings SET recorder_id=%s WHERE id=%s',(example['organizer_id'],example['meeting_id']))
        counts={r['TABLE_NAME']:db.execute('SELECT COUNT(*) FROM `'+r['TABLE_NAME']+'`').fetchone()[0] for r in db.execute('SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA=%s',(name,))}
        return dict(name='孔子课题组（虚构半年模拟）',anchor=base.date().isoformat(),history_start=(base-timedelta(days=177)).date().isoformat(),counts=counts,cases=cases,
                    logins=[dict(name='孔子',username='kongzi',role='大导师',password='Demo12345!'),dict(name='颜回',username='yanhui',role='教师小导师',password='Demo12345!'),dict(name=doctors[0]['name'],username=doctors[0]['username'],role='博士生小导师',password='123456'),dict(name=masters[0]['name'],username=masters[0]['username'],role='硕士',password='123456'),dict(name=masters[1]['name'],username=masters[1]['username'],role='普通硕士',password='123456'),dict(name=next(s for s in active if s['level']=='本科生')['name'],username=next(s for s in active if s['level']=='本科生')['username'],role='本科生',password='123456')])
    except BaseException:
        for path in created:path.unlink(missing_ok=True)
        raise
