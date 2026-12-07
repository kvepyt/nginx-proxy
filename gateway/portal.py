import base64
import getpass
import hashlib
import hmac
import html
import json
import os
import secrets
import sys
import time
from http import HTTPStatus
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs

USERS = ('dkve', 'maria')
AGENTS = ('opencode', 'zeroclaw')
COOKIE = '__Host-agent_session'
TTL = 8 * 3600


def derive(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=16384, r=8, p=1).hex()


def initialize():
    data = {}
    for user in USERS:
        p = getpass.getpass(f'Новый пароль портала для {user}: ')
        if len(p) < 12 or p != getpass.getpass('Повторите пароль: '):
            sys.exit('Требуется совпадающий пароль длиной от 12 символов.')
        salt = secrets.token_bytes(16)
        data[user] = [salt.hex(), derive(p, salt)]
    data['key'] = secrets.token_hex(32)
    os.umask(0o077)
    with open('accounts.json', 'x') as out:
        json.dump(data, out)


def signature(message):
    return hmac.digest(bytes.fromhex(DB['key']), message.encode(), 'sha256').hex()


def app(env, start):
    def reply(code, body='', headers=()):
        start(f'{code} {HTTPStatus(code).phrase}', [
            ('Content-Type', 'text/html; charset=utf-8'), ('Cache-Control', 'no-store'),
            ('X-Content-Type-Options', 'nosniff'), *headers])
        return [body.encode()]

    host = env.get('HTTP_HOST', '')
    path = env['PATH_INFO']
    method = env['REQUEST_METHOD']
    if path == '/' and method in ('GET', 'HEAD') and host == DOMAIN:
        return reply(200, PAGE.replace('DOMAIN_NAME', html.escape(DOMAIN)))
    route = ROUTES.get(host)
    if route is None:
        return reply(403)
    user, agent = route
    if path == '/_gateway/login' and method == 'POST':
        if env.get('HTTP_ORIGIN') != 'https://' + DOMAIN:
            return reply(403, 'Откройте форму входа на портале.')
        size = int(env.get('CONTENT_LENGTH') or 0)
        if not 0 < size <= 4096:
            return reply(400)
        try:
            form = parse_qs(env['wsgi.input'].read(size).decode(), max_num_fields=4)
        except (ValueError, UnicodeError):
            return reply(400)
        salt, expected = DB[user]
        actual = derive(form.get('password', [''])[0], bytes.fromhex(salt))
        if not (hmac.compare_digest(actual, expected) and form.get('user') == [user]
                and form.get('agent') == [agent]):
            return reply(403, f'Данные входа неверны. <a href="https://{DOMAIN}/">Повторить вход</a>')
        payload = f'{host}|{int(time.time()) + TTL}|{secrets.token_hex(16)}'
        token = base64.urlsafe_b64encode(payload.encode()).decode() + '.' + signature(payload)
        return reply(303, headers=[('Location', '/'), ('Set-Cookie',
            f'{COOKIE}={token}; Max-Age={TTL}; Path=/; Secure; HttpOnly; SameSite=Lax')])
    if path == '/_gateway/check':
        try:
            cookies = SimpleCookie(env.get('HTTP_COOKIE', ''))
            raw, mac = cookies[COOKIE].value.split('.')
            payload = base64.urlsafe_b64decode(raw).decode('ascii')
            owner, expiry, _ = payload.split('|')
            if owner == host and int(expiry) > time.time() and hmac.compare_digest(signature(payload), mac):
                native = '; '.join(part.strip() for part in env.get('HTTP_COOKIE', '').split(';')
                                       if part.strip() and part.strip().partition('=')[0] != COOKIE)
                return reply(204, headers=[('X-Native-Cookies', native)])
        except (ValueError, KeyError, UnicodeError):
            pass
        return reply(401)
    if path == '/_gateway/logout' and method == 'POST' and env.get('HTTP_ORIGIN') == 'https://' + host:
        return reply(303, headers=[('Location', 'https://' + DOMAIN + '/'), ('Set-Cookie',
            f'{COOKIE}=; Max-Age=0; Path=/; Secure; HttpOnly; SameSite=Lax')])
    if path == '/_gateway/logout' and method == 'GET':
        return reply(200, '<meta charset=utf-8><form method=post><button>Выйти из агента</button></form>')
    return reply(404)


PAGE = """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Вход в агента</title>
<style>body{font:18px system-ui;max-width:23em;margin:10vh auto;padding:1em;color:#182c3d}label,input,select,button{display:block;width:100%;box-sizing:border-box}input,select,button{font:inherit;padding:.6em;margin:.4em 0 1em}button{background:#234f67;color:white;border:0;border-radius:.3em}</style>
<h1>Вход в агента</h1><form id="login" method="post"><label>Логин<input name="user" required autocomplete="username"></label>
<label>Пароль<input name="password" type="password" required autocomplete="current-password"></label>
<label>Агент<select name="agent"><option value="opencode">OpenCode</option><option value="zeroclaw">ZeroClaw</option></select></label>
<button>Войти</button><output id="message"></output></form><noscript>Для выбора адреса агента включите JavaScript.</noscript>
<script>document.querySelector('form').onsubmit=function(e){let u=this.elements.user.value.trim().toLowerCase();
if(!['maria','dkve'].includes(u)){e.preventDefault();document.querySelector('output').textContent='Проверьте логин';return}
this.elements.user.value=u;this.action='https://'+u+'-'+this.elements.agent.value+'.DOMAIN_NAME/_gateway/login'}</script></html>"""

if __name__ == '__main__' and sys.argv[1:] == ['init']:
    initialize()
else:
    DOMAIN = os.environ['PORTAL_DOMAIN']
    ROUTES = {f'{u}-{a}.{DOMAIN}': (u, a) for u in USERS for a in AGENTS}
    DB = json.loads(Path(os.environ.get('ACCOUNTS_FILE', '/run/accounts.json')).read_text())
