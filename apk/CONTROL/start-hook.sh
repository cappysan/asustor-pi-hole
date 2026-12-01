#!/usr/bin/env sh
# SPDX-License-Identifier: MIT
#
# ------------------------------------------------------------------------------
. /usr/local/AppCentral/cappysan-pi-hole/.env.install
cd ${APKG_PKG_DIR:-/nonexistent} || exit 1
. ${APKG_PKG_DIR}/env

# Data
# ====
# /volumeX/.@cappysan-pi-hole, on the volume of the package, never removed
DATA_DIR=$(/usr/local/bin/python3 ${APKG_PKG_DIR}/CONTROL/settings.py data-dir 2>&1) || {
  logger "[${WHAT}] Error: ${DATA_DIR}"
  exit 1
}
mkdir -p ${DATA_DIR}/etc/pihole ${DATA_DIR}/etc/dnsmasq.d


# Container
# =========
# compose.yml and .env, written in the package folder from compose.yml.dist and env.dist
# and the settings of the ADM application (/usr/etc/cappysan.conf, section [PIHOLE]),
# cf: CONTROL/settings.py
/usr/local/bin/python3 ${APKG_PKG_DIR}/CONTROL/settings.py secure
/usr/local/bin/python3 ${APKG_PKG_DIR}/CONTROL/settings.py write || exit 1


# Certbot
# =======
# Deploy hook, restarts Pi-hole with the renewed certificate
/usr/local/bin/python3 ${APKG_PKG_DIR}/CONTROL/settings.py certbot-register


# SSL
# ===
# Copy the current SSL to pihole
# Certificate can be other than Asustor or Certbot
cd ${DATA_DIR} || exit 1
if test -f /usr/builtin/etc/certificate/ssl.pem; then
  cp -f /usr/builtin/etc/certificate/ssl.pem etc/pihole/tls.pem
elif test -f /usr/builtin/etc/certificate/ssl.chain; then
  cat /usr/builtin/etc/certificate/ssl.key /usr/builtin/etc/certificate/ssl.chain /usr/builtin/etc/certificate/ssl.crt > etc/pihole/tls.pem
else
  cat /usr/builtin/etc/certificate/ssl.key /usr/builtin/etc/certificate/ssl.crt > etc/pihole/tls.pem
fi

exit 0
