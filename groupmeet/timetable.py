"""Structured Excel/CSV timetable preview and append-only, duplicate-safe import."""
import csv
import io
import sys
import zipfile
from datetime import date,datetime,time
from pathlib import Path

from flask import abort,g,jsonify,request,send_file
from werkzeug.exceptions import HTTPException
from . import now
from .auth import login_required
from .busy import bp,validate,term_dates
from .db import get_db,transaction

HEADERS=['课程名称','星期','开始时间','结束时间','开始日期','结束日期']


def workbook_library():
    # Local development fallback; normal installations use requirements.txt.
    try:import defusedxml
    except ImportError:
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'.vendor'))
        import defusedxml
    import openpyxl
    return openpyxl


def date_value(value):
    if isinstance(value,datetime):return value.date().isoformat()
    if isinstance(value,date):return value.isoformat()
    for pattern in ('%Y-%m-%d','%Y/%m/%d','%Y.%m.%d'):
        try:return datetime.strptime(str(value).strip(),pattern).date().isoformat()
        except ValueError:pass
    abort(400,'课表日期无效，请填写如2026-09-01的日期。')


def time_value(value):
    if isinstance(value,(datetime,time)):return value.strftime('%H:%M')
    if isinstance(value,(int,float)) and 0<=value<1:
        minutes=round(value*1440)
        if minutes<1440:return f'{minutes//60:02}:{minutes%60:02}'
    try:return datetime.strptime(str(value).strip(),'%H:%M').strftime('%H:%M')
    except ValueError:abort(400,'课表时间无效，请填写如08:00的实际时间，不能直接填写节次。')


def parse_file():
    upload=request.files.get('timetable')
    if not upload or not upload.filename:abort(400,'请选择Excel或CSV课表。')
    content=upload.stream.read(2*1024*1024+1)
    if len(content)>2*1024*1024:abort(400,'课表文件最多2 MiB。')
    suffix=Path(upload.filename).suffix.lower()
    if suffix=='.csv':
        try:rows=list(csv.reader(io.StringIO(content.decode('utf-8-sig')),strict=True))
        except (UnicodeDecodeError,csv.Error):abort(400,'请使用CSV UTF-8格式。')
    elif suffix=='.xlsx':
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                if len(archive.infolist())>1000 or sum(x.file_size for x in archive.infolist())>10*1024*1024:abort(400,'课表解压后过大，请使用模板整理课程时段。')
                if any(b'<!DOCTYPE' in archive.read(x) or b'<!ENTITY' in archive.read(x) for x in archive.namelist() if x.endswith('.xml')):abort(400,'不支持含DTD或实体声明的课表。')
            library=workbook_library();book=library.load_workbook(io.BytesIO(content),read_only=True,data_only=False,keep_links=False)
            try:
                sheet=book.active
                if sheet.max_row>501 or sheet.max_column!=6:abort(400,'课表最多500行，按模板使用六列；每行一个上课时段。')
                rows=[]
                for cells in sheet.iter_rows():
                    if any(cell.data_type=='f' for cell in cells):abort(400,'课表不能含公式，请粘贴为值后上传。')
                    rows.append([cell.value for cell in cells])
            finally:book.close()
        except HTTPException:raise
        except Exception:abort(400,'Excel文件无法读取，请使用有效的.xlsx模板。')
    else:abort(400,'支持.xlsx和.csv课表；旧.xls请另存为.xlsx。')
    rows=[r for r in rows if any(v is not None and str(v).strip() for v in r)]
    if not rows or [str(v or '').strip() for v in rows[0]]!=HEADERS:abort(400,'表头须为：'+('、'.join(HEADERS))+'。请按模板整理，一行一个时段。')
    if not 1<=len(rows)-1<=500:abort(400,'请填写1至500个课程时段。')
    weekdays={str(i+1):i for i in range(7)}
    for i,word in enumerate('一二三四五六日'):
        for prefix in ('','周','星期'):weekdays[prefix+word]=i
    weekdays.update({'周天':6,'星期天':6})
    result=[]
    for number,row in enumerate(rows[1:],2):
        if len(row)!=6:abort(400,f'第{number}行列数应为六列。')
        title,weekday,start,end,first,last=row
        key=str(int(weekday)) if isinstance(weekday,(int,float)) and int(weekday)==weekday else str(weekday).strip()
        if key not in weekdays:abort(400,f'第{number}行星期无效，请用周一至周日或数字1至7。')
        result.append(validate(dict(kind='course',title=str(title or '').strip(),repeat_weekly='1',weekday=str(weekdays[key]),start_at=date_value(first)+'T'+time_value(start),end_at=date_value(last)+'T'+time_value(end))))
    return result


@bp.get('/busy/template.xlsx')
@login_required
def template():
    book=workbook_library().Workbook();sheet=book.active;sheet.title='课程时段'
    sheet.append(HEADERS);sheet.append(['示例课程','周一','08:00','09:40',*term_dates()])
    for column in 'ABCDEF':sheet.column_dimensions[column].width=20
    sheet.freeze_panes='A2';stream=io.BytesIO();book.save(stream);book.close();stream.seek(0)
    return send_file(stream,as_attachment=True,download_name='课表导入模板.xlsx',mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


def key(row):return tuple(row[k] for k in ('kind','title','repeat_weekly','weekday','start_at','end_at'))


@bp.post('/busy/preview')
@login_required
def preview():
    rows=parse_file();existing={key(r) for r in get_db().execute('SELECT * FROM busy_periods WHERE user_id=%s',(g.user['id'],))};seen=set(existing)
    for row in rows:row['existing']=key(row) in seen;seen.add(key(row))
    return jsonify(rows=rows,new_count=sum(not r['existing'] for r in rows))


@bp.post('/busy/import')
@login_required
def import_file():
    rows=parse_file();created=skipped=0
    from .meeting_rules import schedule_transaction
    with schedule_transaction() as db:
        db.execute('SELECT id FROM users WHERE id=%s FOR UPDATE',(g.user['id'],))
        existing={key(r) for r in db.execute('SELECT * FROM busy_periods WHERE user_id=%s',(g.user['id'],))}
        for row in rows:
            if key(row) in existing:skipped+=1;continue
            db.execute('INSERT INTO busy_periods (kind,title,repeat_weekly,weekday,start_at,end_at,user_id,created_at,updated_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)',(*key(row),g.user['id'],now(),now()))
            existing.add(key(row));created+=1
    return jsonify(created=created,skipped=skipped)
