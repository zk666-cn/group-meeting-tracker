import io
import zipfile
from pathlib import Path
from uuid import uuid4

from flask import abort, current_app

from . import now


def prepare_upload(file, kind):
    """Validate before a DB write. Storage names never contain user-supplied paths."""
    if not file or not file.filename:
        return None
    original = file.filename.replace('\\', '/').rsplit('/', 1)[-1]
    if len(original) > 180:
        abort(400, '附件名称过长，请缩短后上传。')
    ext = Path(original).suffix.lower()
    allowed = {'.pptx'} if kind == 'ppt' else {'.pdf', '.jpg', '.jpeg', '.png'}
    if ext not in allowed:
        abort(400, 'PPT 仅支持 PPTX；结果附件支持 PDF、JPG 和 PNG。')
    content = file.stream.read(current_app.config['MAX_ATTACHMENT_BYTES'] + 1)
    if len(content) > current_app.config['MAX_ATTACHMENT_BYTES']:
        abort(413)
    if not content:
        abort(400, '附件不能为空。')
    valid = False
    if ext == '.pptx':
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                names = set(archive.namelist())
                valid = {'[Content_Types].xml', 'ppt/presentation.xml'} <= names
        except (zipfile.BadZipFile, ValueError):
            pass
    elif ext == '.pdf':
        valid = content.startswith(b'%PDF-')
    elif ext == '.png':
        valid = content.startswith(b'\x89PNG\r\n\x1a\n')
    elif ext in {'.jpg', '.jpeg'}:
        valid = content.startswith(b'\xff\xd8\xff')
    if not valid:
        abort(400, '附件内容与文件格式不符，请上传有效文件。')
    return {'original': original, 'stored': uuid4().hex + ext, 'content': content}


def store_attachment(db, prepared, *, report_id=None, update_id=None):
    target = Path(current_app.config['UPLOAD_FOLDER']) / prepared['stored']
    try:
        with target.open('xb') as stream:
            stream.write(prepared['content'])
        db.execute('''INSERT INTO attachments
            (report_id,update_id,stored_name,original_name,size_bytes,created_at) VALUES (%s,%s,%s,%s,%s,%s)''',
            (report_id, update_id, prepared['stored'], prepared['original'], len(prepared['content']), now()))
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return target
