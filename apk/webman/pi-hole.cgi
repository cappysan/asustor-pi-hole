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

sys.path.insert(0, '/usr/local/AppCentral/cappysan-pi-hole/CONTROL')
import settings  # noqa: E402


REQUEST_METHOD = os.environ.get('REQUEST_METHOD', '')
QUERY_STRING   = os.environ.get('QUERY_STRING', '')
CONTENT_LENGTH = os.environ.get('CONTENT_LENGTH', '')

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


def host_dhcp_server():
    """Name of a NAS process serving DHCP (UDP port 67), such as the DHCP server of ADM,
    or '' when there is none. The docker-proxy of the Pi-hole DHCP passthrough is
    ignored, and so is Pi-hole itself, which runs in its own network namespace."""
    inodes = set()
    for path in ('/proc/net/udp', '/proc/net/udp6'):
        try:
            with open(path) as f:
                next(f)
                for line in f:
                    cols = line.split()
                    if cols[1].rsplit(':', 1)[1] == '0043':
                        inodes.add(cols[9])
        except Exception:
            pass
    if not inodes:
        return ''
    for pid in os.listdir('/proc'):
        if not pid.isdigit():
            continue
        try:
            for fd in os.listdir('/proc/%s/fd' % pid):
                link = os.readlink('/proc/%s/fd/%s' % (pid, fd))
                if link.startswith('socket:[') and link[8:-1] in inodes:
                    with open('/proc/%s/comm' % pid) as f:
                        name = f.read().strip()
                    if name != 'docker-proxy':
                        return name
                    break
        except Exception:
            pass
    return ''


def get_settings():
    d = settings.get_all()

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
        'host_dhcp':            host_dhcp_server(),
        'hostname':             hostname,
        'fqdn':                 fqdn,
        'lan_ips':              lan_ips,
        'lan_status':           lan_status,
        'gateway_ip':           gateway_ip,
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
    }

    # An empty password means "unchanged": keep the current one
    if not updates['FTLCONF_webserver_api_password']:
        del updates['FTLCONF_webserver_api_password']

    # compose.yml is written again with the DHCP setting when Pi-hole restarts
    settings.set_values(updates)

    return {'success': True}


def restart_pihole():
    if not os.path.isfile(PIHOLE_CONTROL):
        return {'success': True, 'warning': 'cappysan-pi-hole package is not installed.'}
    run_control(PIHOLE_CONTROL, 'restart')
    return {'success': True}


# Uptime
# ======
DOCKER_CANDIDATES = ['/usr/local/AppCentral/docker-ce/bin/docker', '/usr/local/bin/docker', '/usr/bin/docker']


def daemon_uptime():
    """Seconds since the pihole container started, or -1 when it is not running."""
    import calendar, time
    docker = next((p for p in DOCKER_CANDIDATES if os.path.isfile(p)), None)
    if not docker:
        return -1
    try:
        out = subprocess.run([docker, 'inspect', '-f', '{{.State.Running}} {{.State.StartedAt}}', 'pihole'],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5).stdout.decode().split()
        if len(out) != 2 or out[0] != 'true':
            return -1
        # e.g. 2026-11-27T19:52:01.123456789Z
        started = calendar.timegm(time.strptime(out[1][:19], '%Y-%m-%dT%H:%M:%S'))
        return max(0, int(time.time() - started))
    except Exception:
        return -1


PARAMS = get_params()
ACT    = param(PARAMS, 'act')
TAB    = param(PARAMS, 'tab')

if ACT == 'get':
    if TAB == 'settings':
        respond(dict(get_settings(), uptime=daemon_uptime()))
    else:
        respond({'success': True})

elif ACT == 'set':
    if TAB == 'settings':
        respond(set_settings(PARAMS))
    else:
        respond({'success': True})

elif ACT == 'restart':
    respond(restart_pihole())

elif ACT == 'status':
    respond({'success': True, 'uptime': daemon_uptime()})

else:
    respond({'success': False, 'error_code': 400, 'error_msg': 'Unknown action'})
