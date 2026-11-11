"""Export rendered HTML for visual checks without changing the demo database."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from groupmeet import create_app

app = create_app()
target = ROOT / 'artifacts' / 'preview'
target.mkdir(parents=True, exist_ok=True)
css = (ROOT / 'groupmeet' / 'static' / 'style.css').read_text(encoding='utf-8')
for filename, path, user_id in (
    ('login', '/login', None),
    ('register', '/register', None),
    ('student-home', '/', 3),
    ('teacher-home', '/', 1),
    ('teacher-report', '/reports/1', 1),
    ('task-review', '/tasks/1', 1),
    ('new-meeting', '/meetings/new', 2),
):
    client = app.test_client()
    if user_id:
        with client.session_transaction() as session:
            session['user_id'] = user_id
    response = client.get(path)
    assert response.status_code == 200, (path, response.status_code)
    html = response.get_data(as_text=True)
    html = re.sub(r'<link rel="stylesheet" href="/static/style\.css[^\"]*">', lambda m: '<style>' + css + '</style>', html)
    html = re.sub(r'<script src="/static/app\.js[^\"]*" defer></script>', '', html)
    output = target / (filename + '.html')
    output.write_text(html, encoding='utf-8')
    print(output.as_uri())
