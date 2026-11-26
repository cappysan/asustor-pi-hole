#!/usr/local/bin/python3
# Pi-Hole CGI
# SPDX-License-Identifier: MIT

import configparser
import json
import os
import re
import socket
import subprocess
import sys
from urllib.parse import parse_qs

REQUEST_METHOD = os.environ.get('REQUEST_METHOD', '')
QUERY_STRING   = os.environ.get('QUERY_STRING', '')
CONTENT_LENGTH = os.environ.get('CONTENT_LENGTH', '')
APKG_CFG_DIR   = os.environ.get('APKG_CFG_DIR', '')

CFG_DIR                = APKG_CFG_DIR or '/share/Configuration/pi-hole'
CUSTOM_ENV             = os.path.join(CFG_DIR, 'custom.env')
APACHE_SITES_AVAILABLE = os.path.join(CFG_DIR, 'deps.d', 'apache', 'sites-available')
APACHE_SITES_ENABLED   = os.path.join(CFG_DIR, 'deps.d', 'apache', 'sites-enabled')
APACHE_CONF_AVAILABLE  = os.path.join(APACHE_SITES_AVAILABLE, 'pi-hole.conf')
APACHE_CONF_ENABLED    = os.path.join(APACHE_SITES_ENABLED, 'pi-hole.conf')
APACHE_CONF_TEMPLATE   = '/usr/local/AppCentral/cappysan-pi-hole/CONTROL/apache.conf'
COMPOSE_YML            = os.path.join(CFG_DIR, 'compose.yml')

PIHOLE_CONTROL = '/usr/local/AppCentral/cappysan-pi-hole/CONTROL/start-stop.sh'


def get_params():
    body = ''
    if REQUEST_METHOD == 'POST' and CONTENT_LENGTH:
        try:
            length = int(CONTENT_LENGTH)
        except ValueError:
            length = 0
        if length > 0:
            body = sys.stdin.read(length)

    params = {}
    for source in (QUERY_STRING, body):
        if not source:
            continue
        for key, values in parse_qs(source, keep_blank_values=True).items():
            if values:
                params[key] = values[0]
    return params


def param(params, key, default=''):
    return params.get(key, default)


def respond(data):
    print('Content-Type: application/json\r\n\r\n' + json.dumps(data), end='', flush=True)


def truthy(v):
    return str(v).strip().lower() in ('true', '1', 'yes', 'on')


def parse_custom_env(path):
    data = {}
    try:
        with open(path) as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith('#'):
                    continue
                m = re.match(r'^\s*([A-Za-z0-9_]+)\s*[:=]\s*(.*)$', line)
                if m:
                    data[m.group(1)] = m.group(2).strip().strip("'").strip('"')
    except Exception:
        pass
    return data


def rewrite_custom_env(path, updates):
    try:
        with open(path) as f:
            lines = f.readlines()
    except Exception:
        lines = []

    def render(key, val):
        if key.startswith('FTLCONF_'):
            return '%s: %s\n' % (key, val)
        return '%s=%s\n' % (key, val)

    seen = set()
    out = []
    for line in lines:
        m = re.match(r'^\s*([A-Za-z0-9_]+)\s*[:=]', line)
        if m and m.group(1) in updates:
            key = m.group(1)
            out.append(render(key, updates[key]))
            seen.add(key)
        else:
            out.append(line)

    for key, val in updates.items():
        if key not in seen:
            if out and not out[-1].endswith('\n'):
                out[-1] = out[-1] + '\n'
            out.append(render(key, val))

    with open(path, 'w') as f:
        f.writelines(out)
    try:
        os.chmod(path, 0o640)
    except Exception:
        pass


def toggle_compose_dhcp(path, enabled):
    try:
        with open(path) as f:
            src = f.read()
    except Exception:
        return

    def toggle(text, marker_re, enable):
        def repl(m):
            line = m.group(0)
            stripped = line.lstrip()
            indent = line[:len(line) - len(stripped)]
            if enable:
                return indent + re.sub(r'^#\s?', '', stripped)
            if stripped.startswith('#'):
                return line
            return indent + '# ' + stripped
        return re.sub(marker_re, repl, text, flags=re.MULTILINE)

    src = toggle(src, r'^[ \t]*#?\s*-\s*"?67:67/udp"?.*$', enabled)
    src = toggle(src, r'^[ \t]*#?\s*-\s*NET_ADMIN\s*$', enabled)

    with open(path, 'w') as f:
        f.write(src)


def read_define(path, key):
    try:
        with open(path) as f:
            for line in f:
                m = re.match(r'^Define\s+' + re.escape(key) + r'\s+(.+)$', line.strip())
                if m:
                    return m.group(1).strip()
    except Exception:
        pass
    return ''


def get_lan_info():
    lan_ips = {'lan1': '', 'lan2': ''}
    default_gateway = ''
    try:
        with open('/etc/nas.conf') as f:
            raw = '[__root__]\n' + f.read()
        cp = configparser.RawConfigParser()
        cp.read_string(raw)
        for s in cp.sections():
            if s.lower() != 'network':
                continue
            for k, v in cp.items(s):
                k_lower = k.lower()
                if k_lower in ('lan1ip', 'lan1_ip'):
                    lan_ips['lan1'] = v.strip()
                if k_lower in ('lan2ip', 'lan2_ip'):
                    lan_ips['lan2'] = v.strip()
                if k_lower in ('defaultgateway', 'default_gateway'):
                    default_gateway = v.strip()
    except Exception:
        pass

    gateway_ip = lan_ips.get(default_gateway, '')
    lan_status = {'lan1': bool(lan_ips['lan1']), 'lan2': bool(lan_ips['lan2'])}
    return lan_ips, lan_status, gateway_ip


def run_control(path, arg):
    if not os.path.isfile(path):
        return None
    try:
        subprocess.Popen([path, arg], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except Exception:
        return False


def get_settings():
    d = parse_custom_env(CUSTOM_ENV)

    hostname = ''
    fqdn = ''
    try:
        hostname = socket.gethostname()
        fqdn = socket.getfqdn()
    except Exception:
        pass

    lan_ips, lan_status, gateway_ip = get_lan_info()

    tls_validity = d.get('FTLCONF_webserver_tls_validity', '0')
    tls_validity = int(tls_validity) if tls_validity.isdigit() else 0

    return {
        'success':              True,
        'tz':                   d.get('TZ', ''),
        # Never send the password back to the browser, only whether it is set
        'web_password_set':     bool(d.get('FTLCONF_webserver_api_password', '')),
        'web_http':             d.get('WEB_HTTP', ''),
        'web_https':            d.get('WEB_HTTPS', ''),
        'tls_validity':         tls_validity,
        'dhcp_passthrough':     truthy(d.get('DHCP_PASSTHROUGH', 'false')),
        'web_url_override':     d.get('WEB_URL_OVERRIDE', ''),
        'apache_proxy_enabled': os.path.isfile(APACHE_CONF_AVAILABLE),
        'hostname':             hostname,
        'fqdn':                 fqdn,
        'lan_ips':              lan_ips,
        'lan_status':           lan_status,
        'gateway_ip':           gateway_ip,
    }


def get_apache():
    hostname = 'pi-hole'
    fqdn     = '${hostname}.${domain}'
    redirect = 'https://${server_fqdn}/'
    proxy_to = 'https://127.0.0.1:5011/'

    if os.path.isfile(APACHE_CONF_AVAILABLE):
        hostname = read_define(APACHE_CONF_AVAILABLE, 'hostname') or hostname
        fqdn     = read_define(APACHE_CONF_AVAILABLE, 'server_fqdn') or fqdn
        redirect = read_define(APACHE_CONF_AVAILABLE, 'redirect_to') or redirect
        proxy_to = read_define(APACHE_CONF_AVAILABLE, 'proxy_to') or proxy_to

    return {
        'success':            True,
        'apache_hostname':    hostname,
        'apache_fqdn':        fqdn,
        'apache_redirect_to': redirect,
        'apache_proxy_to':    proxy_to,
    }


def set_settings(params):
    dhcp = param(params, 'dhcp_passthrough')

    updates = {
        'TZ':                             param(params, 'tz'),
        'WEB_HTTP':                       param(params, 'web_http'),
        'WEB_HTTPS':                      param(params, 'web_https'),
        'FTLCONF_webserver_api_password': param(params, 'web_password'),
        'FTLCONF_webserver_tls_validity': param(params, 'tls_validity', '0'),
        'DHCP_PASSTHROUGH':               dhcp,
        'WEB_URL_OVERRIDE':               param(params, 'web_url_override'),
    }

    # An empty password means "unchanged": keep the current one
    if not updates['FTLCONF_webserver_api_password']:
        del updates['FTLCONF_webserver_api_password']

    os.makedirs(CFG_DIR, exist_ok=True)
    rewrite_custom_env(CUSTOM_ENV, updates)
    toggle_compose_dhcp(COMPOSE_YML, truthy(dhcp))

    return {'success': True}


def set_apache(params):
    hostname = param(params, 'apache_hostname') or 'pi-hole'
    fqdn     = param(params, 'apache_fqdn') or '${hostname}.${domain}'
    redirect = param(params, 'apache_redirect_to') or 'https://${server_fqdn}/'
    proxy_to = param(params, 'apache_proxy_to') or 'https://127.0.0.1:5011/'

    os.makedirs(APACHE_SITES_AVAILABLE, exist_ok=True)
    if not os.path.isfile(APACHE_CONF_AVAILABLE) and os.path.isfile(APACHE_CONF_TEMPLATE):
        with open(APACHE_CONF_TEMPLATE) as src, open(APACHE_CONF_AVAILABLE, 'w') as dst:
            dst.write(src.read())

    try:
        with open(APACHE_CONF_AVAILABLE) as f:
            lines = f.readlines()
    except Exception:
        lines = []

    out = []
    for line in lines:
        if line.startswith('Define hostname '):
            out.append('Define hostname    %s\n' % hostname)
        elif line.startswith('Define server_fqdn '):
            out.append('Define server_fqdn %s\n' % fqdn)
        elif line.startswith('Define redirect_to '):
            out.append('Define redirect_to %s\n' % redirect)
        elif line.startswith('Define proxy_to '):
            out.append('Define proxy_to    %s\n' % proxy_to)
        else:
            out.append(line)

    with open(APACHE_CONF_AVAILABLE, 'w') as f:
        f.writelines(out)

    os.makedirs(APACHE_SITES_ENABLED, exist_ok=True)
    try:
        os.remove(APACHE_CONF_ENABLED)
    except Exception:
        pass
    try:
        os.symlink(os.path.join('..', 'sites-available', 'pi-hole.conf'), APACHE_CONF_ENABLED)
    except Exception:
        pass

    return {'success': True}


def restart_pihole():
    if not os.path.isfile(PIHOLE_CONTROL):
        return {'success': True, 'warning': 'cappysan-pi-hole package is not installed.'}
    run_control(PIHOLE_CONTROL, 'restart')
    return {'success': True}


PARAMS = get_params()
ACT    = param(PARAMS, 'act')
TAB    = param(PARAMS, 'tab')

if ACT == 'get':
    if TAB == 'settings':
        respond(get_settings())
    elif TAB == 'apache':
        respond(get_apache())
    else:
        respond({'success': True})

elif ACT == 'set':
    if TAB == 'settings':
        respond(set_settings(PARAMS))
    elif TAB == 'apache':
        respond(set_apache(PARAMS))
    else:
        respond({'success': True})

elif ACT == 'restart':
    respond(restart_pihole())

else:
    respond({'success': False, 'error_code': 400, 'error_msg': 'Unknown action'})
