"""Verify real CLI entry points without leaving an HTTP process running."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import requests

ROOT = Path(__file__).resolve().parents[1]


def main():
    with socket.socket() as listener:
        listener.bind(('127.0.0.1',0))
        port=listener.getsockname()[1]
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    with (ROOT/'reports/server-smoke.log').open('w',encoding='utf-8') as log:
        process = subprocess.Popen([sys.executable,'-m','be.serve','--port',str(port)],
                                   cwd=ROOT,stdout=log,stderr=log,creationflags=flags)
        try:
            deadline=time.monotonic()+15
            while time.monotonic()<deadline:
                if process.poll() is not None:
                    raise RuntimeError('Server exited; see server-smoke.log')
                try:
                    response=requests.get(f'http://127.0.0.1:{port}/health',timeout=1)
                    if response.status_code == 200:
                        break
                except requests.RequestException:
                    time.sleep(0.1)
            else:
                raise RuntimeError('Server health timeout')
            assert response.json()['database']=='postgresql'
            worker=subprocess.run([sys.executable,'-m','be.worker','--once'],cwd=ROOT,
                                  capture_output=True,text=True,timeout=15,check=True,creationflags=flags)
            result={'serve_cli':'passed','health':response.json(),'worker_cli':worker.stdout.strip()}
            (ROOT/'reports/cli-smoke.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
            print(json.dumps(result))
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__ == '__main__':
    main()
