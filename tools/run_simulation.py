"""Run with PyCharm or python tools/run_simulation.py; separate from run.py."""
from pathlib import Path
import argparse
import json
import socket
import sys
import threading
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.simulation import SimulationWorkspace, CHANNELS
from tools.setup_mysql import ensure_mysql
from werkzeug.serving import make_server


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--temporary', action='store_true', help='Use a fresh isolated workspace for development checks.')
    args = parser.parse_args()
    # Check all ports before creating any simulation data.
    for port in [5010] + [port for port, _ in CHANNELS]:
        with socket.socket() as sock:
            if sock.connect_ex(('127.0.0.1', port)) == 0:
                raise RuntimeError(f'{port}端口已使用，请先停止之前的模拟测试服务。')
    ensure_mysql()
    directory = ROOT / 'instance' / 'simulation'
    if args.temporary:
        directory = ROOT / 'artifacts' / 'simulation-browser' / uuid4().hex
    workspace = SimulationWorkspace(directory)
    if args.temporary:
        (directory.parent / 'environment.json').write_text(json.dumps({'directory': str(directory),
            'base_url': 'http://127.0.0.1:5010'}), encoding='utf-8')
    servers, workers = [], []
    try:
        servers.append(make_server('127.0.0.1', 5010, workspace.console(), threaded=True))
        for port, _ in CHANNELS:
            servers.append(make_server('127.0.0.1', port, workspace.channel(port), threaded=True))
        for server in servers:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            workers.append(worker)
        print('模拟测试控制台：http://127.0.0.1:5010/\n三个窗口登录互不影响；Ctrl+C停止模拟服务，原系统5000不受影响。', flush=True)
        while True:
            workers[0].join(1)
    except KeyboardInterrupt:
        pass
    finally:
        for server in servers:
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    main()
