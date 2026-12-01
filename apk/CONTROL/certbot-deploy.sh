#!/usr/bin/env sh
# SPDX-License-Identifier: MIT
#
# Certbot deploy hook: restart Pi-hole with the renewed certificate.
# Registered in /usr/etc/cappysan.conf, section [CERTBOT], key deploy.pi-hole
#
. /usr/local/AppCentral/cappysan-pi-hole/.env.install
cd ${APKG_PKG_DIR:-/nonexistent} || exit 1

if test -f "${APKG_PKG_DIR}/active"; then
  ./CONTROL/start-stop.sh restart
fi
