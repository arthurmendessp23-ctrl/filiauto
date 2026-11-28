"""Validate a synthetic user's actual console action link without printing account logs."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import time
from urllib.parse import urlsplit
from urllib.request import Request, ProxyHandler, build_opener
from uuid import uuid4


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--environment', choices=['development', 'staging'], default='staging')
    args = parser.parse_args()
    stage = args.environment == 'staging'
    base = 'http://127.0.0.1:' + ('8770' if stage else '8769')
    auth = 'http://127.0.0.1:' + ('29099' if stage else '19099')
    project = 'demo-filiauto-' + args.environment
    compose = ['docker', 'compose']
    if stage:
        compose += ['-p', 'filiauto-staging', '--env-file', 'filiauto/docker/staging.env']
    compose += ['-f', 'filiauto/compose.yaml']
    opener = build_opener(ProxyHandler({}))
    email, password = uuid4().hex + '@example.test', 'Senha de teste link publico'

    def post(path, payload):
        request = Request(base + '/api/v1' + path, data=json.dumps(payload).encode(),
            headers={'Origin': base, 'Content-Type': 'application/json'})
        with opener.open(request, timeout=10) as response:
            return response.status

    assert post('/auth/register', {'email': email, 'password': password}) == 201
    with opener.open(auth + '/emulator/v1/projects/' + project + '/oobCodes', timeout=5) as response:
        record = next(row for row in json.load(response)['oobCodes'] if row['email'] == email)
    link = None
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not link:
        # Never display, save or include this output in exceptions: it contains OOB links.
        result = subprocess.run(compose + ['logs', '--no-color', '--since', '30s', 'emulators'],
            cwd=Path(__file__).resolve().parents[2], capture_output=True, text=True, encoding='utf-8', errors='replace', check=True)
        for line in result.stdout.splitlines():
            if record['oobCode'] in line:
                match = re.search(r'http://127\.0\.0\.1:\d+/emulator/action\?[^\s\x1b]+', line)
                if match:
                    link = match[0]
        if not link:
            time.sleep(.1)
    assert link, 'O link da fixture não apareceu no console.'
    assert urlsplit(link).netloc == urlsplit(auth).netloc, 'Porta pública incorreta.'
    with opener.open(link, timeout=5) as response:
        assert response.status == 200
        assert 'success' in json.load(response)['authEmulator']
    assert post('/auth/login', {'email': email, 'password': password}) == 200
    print('Link de confirmação ' + args.environment + ': porta pública correta, ação consumida e login verificado OK.')


if __name__ == '__main__':
    main()
