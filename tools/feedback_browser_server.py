"""Temporary isolated MySQL website for the browser regression script."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from werkzeug.serving import make_server
from tests.test_workflow import MySQLWorkflowFixture, pptx

fixture = MySQLWorkflowFixture()
fixture.setUp()
folder = ROOT / 'artifacts' / 'feedback-browser'
folder.mkdir(parents=True, exist_ok=True)
(folder / 'bad.pptx').write_bytes(b'not a presentation')
(folder / 'valid.pptx').write_bytes(pptx().getvalue())
(folder / 'environment.json').write_text(json.dumps({
    'base_url': 'http://127.0.0.1:5058', 'database': fixture.database_name,
    'bad_file': str(folder / 'bad.pptx'), 'valid_file': str(folder / 'valid.pptx'),
}), encoding='utf-8')
server = make_server('127.0.0.1', 5058, fixture.app, threaded=True)
try:
    print('Isolated browser-test site ready: http://127.0.0.1:5058', flush=True)
    server.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    server.server_close()
    fixture.tearDown()
