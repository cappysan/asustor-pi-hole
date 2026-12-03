#!/usr/local/bin/python3
# SPDX-License-Identifier: MIT
"""Pi-hole settings of the ADM application, stored in /usr/etc/cappysan.conf.

The file is shared with the other Cappysan packages, only the [PIHOLE] section is
changed. Its keys are the environment variables of the container:

    [PIHOLE]
    TZ = Europe/Paris
    WEB_HTTP = 0.0.0.0:5010
    WEB_HTTPS = 0.0.0.0:5011
    FTLCONF_webserver_api_password = admin
    FTLCONF_webserver_tls_validity = 0
    DHCP_PASSTHROUGH = false

A missing key uses the value of the package template, env.dist.

The container files, compose.yml and .env, are written in the package folder from
the package templates and the settings, so they can be recreated after a re-install.

The Pi-hole data is kept in /volumeX/.@cappysan-pi-hole/etc/{pihole,dnsmasq.d}, on the
volume where the package is installed, so it survives upgrades and re-installs.
It is never removed.

The certbot deploy hook is registered in the [CERTBOT] section:

    [CERTBOT]
    deploy.pi-hole = /usr/local/AppCentral/cappysan-pi-hole/CONTROL/certbot-deploy.sh

Usage: settings.py write               write compose.yml and .env
       settings.py data-dir            print the Pi-hole data folder
       settings.py get KEY             print one setting
       settings.py secure              chmod 600 the settings file
       settings.py certbot-register    add the certbot deploy hook
       settings.py certbot-unregister  remove the certbot deploy hook
"""
import configparser
import os
import re
import sys

CONF_FILE = '/usr/etc/cappysan.conf'
SECTION   = 'PIHOLE'
PKG_DIR   = '/usr/local/AppCentral/cappysan-pi-hole'
TEMPLATE  = PKG_DIR + '/env.dist'
COMPOSE   = PKG_DIR + '/compose.yml.dist'
VERSION   = PKG_DIR + '/version'
CERTBOT_KEY  = 'deploy.pi-hole'
CERTBOT_HOOK = PKG_DIR + '/CONTROL/certbot-deploy.sh'
KEYS      = ('TZ', 'WEB_HTTP', 'WEB_HTTPS', 'FTLCONF_webserver_api_password',
             'FTLCONF_webserver_tls_validity', 'DHCP_PASSTHROUGH')
LINE_RE   = re.compile(r'^\s*([A-Za-z0-9_]+)\s*([:=])\s*(.*)$')


def secure():
    """The file holds passwords: readable by root only."""
    try:
        os.chmod(CONF_FILE, 0o600)
    except Exception:
        pass


def load():
    secure()
    cp = configparser.RawConfigParser()
    cp.optionxform = str
    try:
        cp.read(CONF_FILE)
    except Exception:
        pass
    return cp


def template_values():
    values = {}
    try:
        with open(TEMPLATE) as f:
            for line in f:
                if line.strip().startswith('#'):
                    continue
                m = LINE_RE.match(line)
                if m:
                    values[m.group(1)] = m.group(3).strip().strip("'").strip('"')
    except Exception:
        pass
    return values


def get_all():
    """The settings, with the template values for the missing ones."""
    values = {k: v for k, v in template_values().items() if k in KEYS}
    cp = load()
    if cp.has_section(SECTION):
        for key in KEYS:
            if cp.has_option(SECTION, key):
                values[key] = cp.get(SECTION, key)
    return values


def get(key):
    return get_all().get(key, '')


def save(cp):
    os.makedirs(os.path.dirname(CONF_FILE), exist_ok=True)
    tmp = CONF_FILE + '.pi-hole.tmp'
    with open(tmp, 'w') as f:
        cp.write(f)
    os.chmod(tmp, 0o600)
    os.replace(tmp, CONF_FILE)


def set_values(updates):
    """Change some settings, the other sections of the file are kept."""
    cp = load()
    if not cp.has_section(SECTION):
        cp.add_section(SECTION)
    for key, value in updates.items():
        if key in KEYS:
            cp.set(SECTION, key, value)
    save(cp)


def certbot_register(register=True):
    """Add, update or remove the certbot deploy hook of Pi-hole."""
    cp = load()
    if register:
        if not cp.has_section('CERTBOT'):
            cp.add_section('CERTBOT')
        if cp.has_option('CERTBOT', CERTBOT_KEY) and cp.get('CERTBOT', CERTBOT_KEY) == CERTBOT_HOOK:
            return
        cp.set('CERTBOT', CERTBOT_KEY, CERTBOT_HOOK)
    else:
        if not cp.has_section('CERTBOT') or not cp.has_option('CERTBOT', CERTBOT_KEY):
            return
        cp.remove_option('CERTBOT', CERTBOT_KEY)
    save(cp)


def render(key, value):
    if key.startswith('FTLCONF_'):
        return '%s: %s' % (key, value)
    return '%s=%s' % (key, value)


def env_content():
    """The template, with the settings in place of its values."""
    values = get_all()
    out, seen = [], set()
    try:
        with open(TEMPLATE) as f:
            lines = f.read().splitlines()
    except Exception:
        lines = []
    for line in lines:
        m = LINE_RE.match(line)
        if m and not line.strip().startswith('#') and m.group(1) in values:
            # Same separator as the template line
            sep = '=' if m.group(2) == '=' else ': '
            out.append(m.group(1) + sep + values[m.group(1)])
            seen.add(m.group(1))
        else:
            out.append(line)
    for key in KEYS:
        if key not in seen and key in values:
            out.append(render(key, values[key]))
    return '\n'.join(out) + '\n'


def compose_content():
    """compose.yml of the package, with the DHCP lines enabled or not."""
    with open(COMPOSE) as f:
        src = f.read()
    enable = get('DHCP_PASSTHROUGH').strip().lower() in ('true', '1', 'yes', 'on')

    def toggle(text, marker_re):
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

    src = toggle(src, r'^[ \t]*#?\s*-\s*"?67:67/udp"?.*$')
    src = toggle(src, r'^[ \t]*#?\s*-\s*NET_ADMIN\s*$')
    return src


def data_dir():
    """/volumeX/.@cappysan-pi-hole, on the volume of the package:
    /usr/local/AppCentral/cappysan-pi-hole -> /volumeX/.@plugins/AppCentral/cappysan-pi-hole"""
    real   = os.path.realpath(PKG_DIR)
    volume = real.split('/')[1]
    if not re.match(r'^volume[0-9]+$', volume):
        raise RuntimeError('The package is not installed on a volume: ' + real)
    return '/%s/.@cappysan-pi-hole' % volume


# Warning at the start of each generated file
HEADER = ('# This file is generated by the Pi-hole application of ADM, from its settings.\n'
          '# Do not edit it: changes are overwritten on start and Apply.\n')


def write_file(path, content, mode):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f:
        f.write(HEADER + content)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def write():
    """compose.yml and .env of the container, in the package folder."""
    try:
        with open(VERSION) as f:
            version = f.read()
    except Exception:
        version = ''
    env = env_content()
    if version and not env.endswith('\n'):
        env += '\n'
    env += version
    if not env.endswith('\n'):
        env += '\n'
    env += 'DATA_DIR=' + data_dir() + '\n'
    write_file(os.path.join(PKG_DIR, '.env'), env, 0o600)
    write_file(os.path.join(PKG_DIR, 'compose.yml'), compose_content(), 0o644)


if __name__ == '__main__':
    if sys.argv[1:] == ['write']:
        write()
    elif sys.argv[1:] == ['data-dir']:
        try:
            print(data_dir())
        except RuntimeError as e:
            sys.stderr.write(str(e) + '\n')
            sys.exit(1)
    elif sys.argv[1:] == ['certbot-register']:
        certbot_register(True)
    elif sys.argv[1:] == ['certbot-unregister']:
        certbot_register(False)
    elif sys.argv[1:] == ['secure']:
        secure()
    elif len(sys.argv) == 3 and sys.argv[1] == 'get':
        print(get(sys.argv[2]))
    else:
        sys.stderr.write(__doc__)
        sys.exit(1)
