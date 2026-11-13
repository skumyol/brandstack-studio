#!/usr/bin/env python3
"""Verify disposable production containers through the real Next.js API proxy.

Build both images first. This creates an isolated network and test containers,
uses mock AI responses without provider keys, and removes only those resources
on exit. It does not deploy anything or touch existing Docker volumes/accounts.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
import urllib.error
import urllib.request
import uuid


def docker(*args):
    return subprocess.run(['docker', *args], text=True, capture_output=True, check=True).stdout.strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--api-image', default='brandstack-api-check')
    parser.add_argument('--web-image', default='brandstack-web-check')
    args = parser.parse_args()
    scope = 'brandstack-check-' + uuid.uuid4().hex[:12]
    network = None
    containers = []
    try:
        network = docker('network', 'create', scope)
        containers.append(docker('run', '--rm', '--detach', '--name', scope + '-api', '--network', scope,
            '--network-alias', 'api', '--env', 'APP_SECRET=isolated-stack-check-never-use-in-production',
            '--env', 'JWT_SECRET=isolated-stack-jwt-check', '--env', 'ENCRYPTION_KEY=isolated-stack-encryption-check',
            '--env', 'RATE_LIMIT_READ_REQUESTS=8', args.api_image))
        containers.append(docker('run', '--rm', '--detach', '--name', scope + '-web', '--network', scope,
            '--publish', '127.0.0.1::4567', '--env', 'BACKEND_INTERNAL_URL=http://api:8765', args.web_image))
        base = 'http://' + docker('port', containers[-1], '4567/tcp')
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(base + '/api/health', timeout=1) as response:
                    if response.status == 200 and json.load(response).get('ok') is True:
                        break
            except (OSError, urllib.error.URLError):
                time.sleep(0.25)
        else:
            raise AssertionError('Production web/API proxy failed to become healthy')

        def request(method, path, body=None, token=None):
            headers = {'Content-Type': 'application/json'}
            if token:
                headers['Authorization'] = f'Bearer {token}'
            req = urllib.request.Request(base + '/api' + path, method=method, headers=headers,
                data=json.dumps(body).encode() if body is not None else None)
            try:
                return urllib.request.urlopen(req, timeout=30)
            except urllib.error.HTTPError as error:
                return error

        with request('POST', '/auth/register', {'email': 'stack-check@brandstack.dev', 'name': 'Stack check', 'password': 'Disposable-stack-password-923!'}) as response:
            assert response.status == 200
            flags = response.headers.get('Set-Cookie', '').lower()
            assert 'secure' in flags and 'httponly' in flags and 'samesite=lax' in flags
            token = json.load(response)['access_token']
        print('PASS: production web/API proxy, registration and Secure/HttpOnly cookie forwarding', flush=True)
        with request('POST', '/projects', {'name': 'Isolated proxy verification / 港畔'}, token) as response:
            assert response.status == 200
            pid = json.load(response)['id']
        body = {'provider': 'mock', 'model': 'mock-brandstack', 'workflow_step': 'client_review', 'message': 'Check streamed delivery through the production proxy.'}
        with request('POST', f'/projects/{pid}/chat/stream', body, token) as response:
            assert response.status == 200
            assert 'text/event-stream' in response.headers.get('Content-Type', '')
            assert 'no-transform' in response.headers.get('Cache-Control', '')
            chunks = []
            done_at = None
            event = ''
            for raw in response:
                line = raw.decode('utf-8').rstrip('\r\n')
                if line.startswith('event: '):
                    event = line[7:]
                elif line.startswith('data: '):
                    data = json.loads(line[6:])
                    assert event != 'error', data
                    if event == 'chunk':
                        chunks.append((time.monotonic(), data['text']))
                    if event == 'done':
                        done_at = time.monotonic()
                        assert data['full_response'] == ''.join(text for _, text in chunks)
            assert len(chunks) >= 3 and done_at is not None
            assert done_at - chunks[0][0] >= 0.05, 'Proxy delivered the entire response in a buffered burst'
        print(f'PASS: {len(chunks)} SSE chunks arrived incrementally through Next.js and completed intact', flush=True)
        for _ in range(10):
            with request('GET', '/projects', token=token) as response:
                response.read()
                if response.status == 429:
                    assert int(response.headers.get('Retry-After', '0')) > 0
                    break
                assert response.status == 200
        else:
            raise AssertionError('Rate limit was not enforced through the proxy')
        print('PASS: authenticated read limit and Retry-After survive the production proxy', flush=True)
    except BaseException:
        for container in containers:
            logs = subprocess.run(['docker', 'logs', '--tail', '40', container], text=True, capture_output=True)
            print(logs.stdout + logs.stderr)
        raise
    finally:
        for container in reversed(containers):
            subprocess.run(['docker', 'rm', '--force', container], capture_output=True)
        if network:
            subprocess.run(['docker', 'network', 'rm', network], capture_output=True)


if __name__ == '__main__':
    main()
