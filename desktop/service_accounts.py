"""Profile-scoped service credentials protected by the Windows user account."""
import base64
import hashlib
import json
import secrets
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

GMAIL_SCOPE = 'https://www.googleapis.com/auth/gmail.modify'


def request_json(method, url, *, token='', data=None, form=None, params=None):
    headers = {'Authorization': 'Bearer ' + token} if token else {}
    try:
        with httpx.Client(timeout=15, trust_env=False, follow_redirects=False) as client:
            with client.stream(method, url, headers=headers, json=data, data=form, params=params) as response:
                if not 200 <= response.status_code < 300:
                    raise ValueError(f'The service returned HTTP {response.status_code}. Check the connection and account permissions.')
                body = bytearray()
                for chunk in response.iter_bytes():
                    body.extend(chunk)
                    if len(body) > 2_000_000:
                        raise ValueError('The service response exceeds the reading limit. Narrow the request.')
                return json.loads(body) if body else {}
    except (httpx.HTTPError, json.JSONDecodeError):
        raise ValueError('The service connection failed. Check account status before trying again.') from None


class ServiceAccounts:
    def __init__(self, root):
        self.path = root / 'connected-services.dat'
        self.lock = threading.RLock()
        self.pending = {}
        self.generations = {}
        self.refresh_locks = {}

    def _load(self):
        if not self.path.exists():
            return {}
        import win32crypt
        try:
            _, content = win32crypt.CryptUnprotectData(self.path.read_bytes(), None, None, None, 0)
            return json.loads(content)
        except Exception:
            raise ValueError('Windows could not unlock the saved service connections. Reconnect from the original Windows account.') from None

    def _save(self, accounts):
        import win32crypt
        encrypted = win32crypt.CryptProtectData(json.dumps(accounts).encode(), 'Bob connected services', None, None, None, 0)
        temporary = self.path.with_name('connected-services-' + uuid.uuid4().hex + '.tmp')
        try:
            temporary.write_bytes(encrypted)
            temporary.replace(self.path)
        finally:
            temporary.unlink(missing_ok=True)

    def get(self, scope, service):
        with self.lock:
            return dict(self._load().get(scope, {}).get(service, {}))

    def put(self, scope, service, account):
        with self.lock:
            accounts = self._load()
            account = {**account, 'connection_id': account.get('connection_id', uuid.uuid4().hex)}
            accounts.setdefault(scope, {})[service] = account
            self._save(accounts)

    def disconnect(self, scope, service):
        if service not in ('gmail', 'instagram'):
            raise ValueError('Choose Gmail or Instagram.')
        with self.lock:
            key = (scope, service)
            self.generations[key] = self.generations.get(key, 0) + 1
            self.pending.pop(key, None)
            accounts = self._load()
            accounts.get(scope, {}).pop(service, None)
            self._save(accounts)
        return True

    def status(self, scope):
        result = {}
        for service in ('gmail', 'instagram'):
            account = self.get(scope, service)
            with self.lock:
                pending = dict(self.pending.get((scope, service), {}))
            result[service] = {'connected': bool(account), 'name': account.get('name', ''),
                               'state': pending.get('state', 'connected' if account else 'disconnected'),
                               'message': pending.get('message', '')}
        return result

    def token(self, scope, service, connection):
        with self.lock:
            refresh_lock = self.refresh_locks.setdefault((scope, service), threading.Lock())
        with refresh_lock:
            account = self.get(scope, service)
            if account.get('connection_id') != connection:
                raise ValueError('Connect ' + service.title() + ' for this profile in Settings → Email & messages.')
            if service == 'gmail' and account.get('expires_at', 0) <= time.time() + 60:
                if not account.get('refresh_token'):
                    raise ValueError('Reconnect Gmail to renew access.')
                renewed = request_json('POST', 'https://oauth2.googleapis.com/token', form={
                    'grant_type': 'refresh_token', 'client_id': account['client_id'],
                    'client_secret': account.get('client_secret', ''), 'refresh_token': account['refresh_token']})
                if not renewed.get('access_token'):
                    raise ValueError('Gmail did not renew access. Reconnect the account.')
                with self.lock:
                    current = self.get(scope, service)
                    if current.get('connection_id') != connection or current.get('refresh_token') != account['refresh_token']:
                        raise ValueError('The Gmail connection changed. Try the request again.')
                    account.update(access_token=renewed['access_token'], expires_at=time.time() + renewed.get('expires_in', 3600))
                    self.put(scope, service, account)
            return account['access_token']

    def connect_gmail(self, scope, client):
        config = client.get('installed', {}) if isinstance(client, dict) else {}
        client_id, client_secret = config.get('client_id', ''), config.get('client_secret', '')
        if not isinstance(client_id, str) or not client_id.endswith('.apps.googleusercontent.com'):
            raise ValueError('Choose the Google OAuth client JSON for a Desktop app.')
        if not isinstance(client_secret, str) or len(client_secret) > 1000:
            raise ValueError('Invalid Google desktop client configuration.')
        key = (scope, 'gmail')
        with self.lock:
            if self.pending.get(key, {}).get('state') == 'authorizing':
                raise ValueError('Finish the Gmail sign-in already open in your browser.')
            generation = self.generations.get(key, 0)
            self.pending[key] = {'state': 'authorizing', 'message': 'Finish Google sign-in in your browser.'}
        threading.Thread(target=self._gmail_authorize, args=(scope, client_id, client_secret, generation), daemon=True).start()
        return self.status(scope)

    def _gmail_authorize(self, scope, client_id, client_secret, generation):
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        outcome = {}

        class Callback(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                parsed = urlparse(self.path)
                query = parse_qs(parsed.query)
                expected_host = '127.0.0.1:' + str(self.server.server_port)
                if (parsed.path != '/callback' or self.headers.get('Host') != expected_host
                        or query.get('state') != [state]):
                    self.send_error(400)
                    return
                outcome.update(code=query.get('code', [''])[0], error=query.get('error', [''])[0])
                body = b'You can return to Bob. The connection status appears in Settings.'
                self.send_response(200)
                self.send_header('Content-Type', 'text/plain; charset=utf-8')
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Cache-Control', 'no-store')
                self.end_headers()
                self.wfile.write(body)

        key = (scope, 'gmail')
        try:
            with HTTPServer(('127.0.0.1', 0), Callback) as server:
                server.timeout = .5
                redirect = f'http://127.0.0.1:{server.server_port}/callback'
                query = {'client_id': client_id, 'redirect_uri': redirect, 'response_type': 'code',
                         'scope': GMAIL_SCOPE, 'access_type': 'offline', 'prompt': 'consent',
                         'state': state, 'code_challenge': challenge, 'code_challenge_method': 'S256'}
                if not webbrowser.open('https://accounts.google.com/o/oauth2/v2/auth?' + urlencode(query)):
                    raise ValueError('Could not open Google sign-in. Check the default browser and reconnect.')
                deadline = time.monotonic() + 180
                while not outcome and time.monotonic() < deadline:
                    with self.lock:
                        if self.generations.get(key, 0) != generation:
                            return
                    server.handle_request()
                if not outcome.get('code') or outcome.get('error'):
                    raise ValueError('Gmail sign-in was cancelled or timed out. Connect again when ready.')
                token = request_json('POST', 'https://oauth2.googleapis.com/token', form={
                    'client_id': client_id, 'client_secret': client_secret, 'code': outcome['code'],
                    'code_verifier': verifier, 'redirect_uri': redirect, 'grant_type': 'authorization_code'})
                if not token.get('refresh_token') or GMAIL_SCOPE not in token.get('scope', '').split():
                    raise ValueError('Google did not grant the required Gmail access. Reconnect and approve the requested scope.')
                profile = request_json('GET', 'https://gmail.googleapis.com/gmail/v1/users/me/profile', token=token['access_token'])
                with self.lock:
                    if self.generations.get(key, 0) != generation:
                        return
                    self.put(scope, 'gmail', {'client_id': client_id, 'client_secret': client_secret,
                                             'refresh_token': token['refresh_token'], 'access_token': token['access_token'],
                                             'expires_at': time.time() + token.get('expires_in', 3600), 'name': profile['emailAddress']})
                    self.pending.pop(key, None)
        except Exception as error:
            with self.lock:
                if self.generations.get(key, 0) == generation:
                    message = str(error) if isinstance(error, ValueError) else 'Gmail connection failed. Try connecting again.'
                    self.pending[key] = {'state': 'error', 'message': message}
