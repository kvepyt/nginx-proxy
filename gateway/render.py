"""Generate the nginx virtual hosts and compose environment."""
import argparse
import re
from pathlib import Path

p = argparse.ArgumentParser()
p.add_argument('domain')
for user in ('dkve', 'maria'):
    p.add_argument('--' + user + '-zeroclaw', required=True, type=int)
args = p.parse_args()
domain = args.domain
if not re.fullmatch(r'(?=.{1,220}$)(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z0-9]+', domain):
    p.error('Укажите DNS-имя портала строчными буквами без порта.')
ports = {'dkve': args.dkve_zeroclaw, 'maria': args.maria_zeroclaw}
if not all(0 < port < 65536 for port in ports.values()):
    p.error('Порт должен быть от 1 до 65535.')
tls = """
    listen 443 ssl;
    access_log /var/log/nginx/access.log agent;
    client_max_body_size 100m;
    ssl_certificate /etc/nginx/ssl/fullchain.pem;
    ssl_certificate_key /etc/nginx/ssl/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
"""
auth = """
        set $portal portal:8000;
        proxy_pass http://$portal;
        proxy_set_header Host $host;
"""
out = """
resolver 127.0.0.11 valid=10s ipv6=off;
limit_req_zone $binary_remote_addr zone=logins:1m rate=6r/m;
map $http_upgrade $agent_connection { default upgrade; '' ''; }
# Keep pairing URLs and credentials out of access logs.
log_format agent '$remote_addr $host $request_method $status $request_time';
access_log /var/log/nginx/access.log agent;
server { listen 80 default_server; server_name _;
    location = /health { return 200 "OK"; }
    location / { return 308 https://DOMAIN/; }
}
server { listen 443 ssl default_server; ssl_reject_handshake on; }
""".replace('DOMAIN', domain)
out += 'server {\n' + tls + f'    server_name {domain};\n' + '''
    location = / { limit_except GET { deny all; }
''' + auth + '''
    }
    location / { return 404; }
}
'''
for user, zport in ports.items():
    for agent, port in [('opencode', 4096), ('zeroclaw', zport)]:
        backend = f'{user}-{agent}'
        out += 'server {\n' + tls + f'    server_name {backend}.{domain};\n' + '''
    location = /_gateway/login {
        client_max_body_size 4k;
        limit_req zone=logins burst=6 nodelay;
        limit_req_status 429;
''' + auth + '''
    }
    location = /_gateway/logout {
''' + auth + '''
    }
    location = /_gateway/check {
        internal;
        proxy_pass_request_body off;
        proxy_set_header Content-Length "";
''' + auth.replace('http://$portal;', 'http://$portal/_gateway/check;') + '''
    }
    location / {
        if ($http_origin !~* "^$|^https://ORIGIN$") { return 403; }
        auth_request /_gateway/check;
        auth_request_set $native_cookies $upstream_http_x_native_cookies;
        proxy_set_header Cookie $native_cookies;
        error_page 401 = @need_login;
        set $backend BACKEND:PORT;
        proxy_pass http://$backend;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $agent_connection;
        proxy_buffering off;
        proxy_read_timeout 1h;
    }
    location @need_login { return 303 https://DOMAIN/; }
}
'''.replace('ORIGIN', re.escape(backend + '.' + domain).replace(r'\.', '[.]')).replace('BACKEND', backend).replace('PORT', str(port)).replace('DOMAIN', domain)
Path('gateway.conf').write_text(out)
Path('portal.env').write_text(f'PORTAL_DOMAIN={domain}\n')
