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
    parser.add_argument('--port-base', type=int, default=None, help='Console port; four windows use the following ports.')
    parser.add_argument('--scenario', choices=['default','confucius'], default='default', help='Use the persistent Confucius six-month workspace on ports 5030-5034.')
    args = parser.parse_args()
    if args.port_base is None:
        args.port_base = 5030 if args.scenario == 'confucius' else 5010
    if not 1024 <= args.port_base <= 65531:
        parser.error('port-base must be between 1024 and 65531')
    # Check all ports before creating any simulation data.
    for port in range(args.port_base, args.port_base + 5):
        with socket.socket() as sock:
            if sock.connect_ex(('127.0.0.1', port)) == 0:
                raise RuntimeError(f'{port}端口已使用，请先停止之前的模拟测试服务。')
    ensure_mysql()
    directory = ROOT / 'instance' / ('simulation-confucius' if args.scenario == 'confucius' else 'simulation')
    if args.temporary:
        directory = ROOT / 'artifacts' / 'simulation-browser' / uuid4().hex
    workspace = SimulationWorkspace(directory, port_base=args.port_base, initial_mode='semester' if args.scenario == 'confucius' else 'empty')
    if args.temporary:
        (directory.parent / 'environment.json').write_text(json.dumps({'directory': str(directory),
            'base_url': f'http://127.0.0.1:{args.port_base}'}), encoding='utf-8')
    servers, workers = [], []
    try:
        servers.append(make_server('127.0.0.1', args.port_base, workspace.console(), threaded=True))
        for port, _ in workspace.channels:
            servers.append(make_server('127.0.0.1', port, workspace.channel(port), threaded=True))
        for server in servers:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            workers.append(worker)
        print(f'模拟测试控制台：http://127.0.0.1:{args.port_base}/\n四个窗口登录互不影响；Ctrl+C停止模拟服务，原系统5000不受影响。', flush=True)
        from groupmeet.weekly import worker
        with worker(lambda: workspace.apps[workspace.channels[0][0]], lock=workspace.lock):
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
