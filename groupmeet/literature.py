"""Literature belongs to a particular report, never an implied completed reading."""
import json
from datetime import date
from urllib.parse import urlsplit
from flask import abort
from . import now, today


def parse(raw):
    try:
        rows = json.loads(raw)
    except (ValueError, TypeError):
        abort(400, '文献数据格式无效。')
    if not isinstance(rows, list) or len(rows) > 50:
        abort(400, '每份汇报最多登记50条文献。')
    result = []
    limits = {'title':500,'authors':500,'publication_year':4,'doi':200,'source_url':2000,'reading_notes':10000,'record_type':20,'read_date':10}
    for row in rows:
        if not isinstance(row, dict):
            abort(400, '文献字段格式无效。')
        item = {}
        for key, limit in limits.items():
            value = row.get(key, '')
            if value is None:
                value = ''
            if not isinstance(value, str) or len(value.strip()) > limit:
                abort(400, '文献字段过长或格式无效。')
            item[key] = value.strip()
        if not item['title'] or item['record_type'] not in {'background','read'}:
            abort(400, '请填写文献题名并选择背景引用或本次已阅读。')
        if item['publication_year'] and (not item['publication_year'].isdigit() or len(item['publication_year']) != 4):
            abort(400, '文献年份须为四位数字或留空。')
        if item['source_url']:
            try:
                url = urlsplit(item['source_url'])
            except ValueError:
                abort(400, '文献链接格式无效。')
            if url.scheme not in {'http','https'} or not url.netloc or url.username or url.password:
                abort(400, '文献链接只支持有效的HTTP或HTTPS原文地址。')
        if item['record_type'] == 'read':
            try:
                item['read_date'] = date.fromisoformat(item['read_date']).isoformat()
            except ValueError:
                abort(400, '本次已阅读须填写有效阅读日期。')
            if item['read_date'] > today():
                abort(400, '已阅读日期不能晚于今天。')
            if not item['reading_notes']:
                abort(400, '本次已阅读须填写简短阅读要点。')
        else:
            item['read_date'], item['reading_notes'] = '', ''
        result.append(item)
    return result


def save(db, report_id, rows):
    db.execute('DELETE FROM report_literature WHERE report_id=%s', (report_id,))
    for row in rows:
        db.execute('''INSERT INTO report_literature (report_id,title,authors,publication_year,doi,source_url,
            record_type,read_date,reading_notes,created_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)''',
            (report_id,row['title'],row['authors'],row['publication_year'],row['doi'],row['source_url'],
             row['record_type'],row['read_date'] or None,row['reading_notes'],now()))


def for_report(db, report_id):
    return db.execute('SELECT * FROM report_literature WHERE report_id=%s ORDER BY id', (report_id,)).fetchall()
