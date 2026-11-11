"""Read-only HTTP smoke check against the local running demo server."""
import http.cookiejar
import re
import urllib.parse
import urllib.request

BASE = 'http://127.0.0.1:5000'
for username, name in [('student', '周同学'), ('teacher', '陈老师'), ('organizer', '林同学')]:
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    page = opener.open(BASE + '/login', timeout=10).read().decode('utf-8')
    token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
    payload = urllib.parse.urlencode(dict(username=username, password='Demo12345!', csrf_token=token)).encode()
    response = opener.open(BASE + '/login', data=payload, timeout=10)
    assert response.status == 200 and response.url == BASE + '/'
    assert name in response.read().decode('utf-8')
    for path in ('/meetings/1', '/meetings/2', '/history'):
        assert opener.open(BASE + path, timeout=10).status == 200
    print(username + ': login, dashboard, meetings, history OK')
