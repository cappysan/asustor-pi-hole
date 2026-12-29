#!/usr/bin/env sh
# SPDX-License-Identifier: MIT
#
. /usr/local/AppCentral/cappysan-pi-hole/.env.install
cd ${APKG_PKG_DIR:-/nonexistent} || exit 1
. ${APKG_PKG_DIR}/env

# Clean
# =====
if test "x${APKG_PKG_STATUS}" != "xupgrade"; then
  logger "[${WHAT}] Delete docker container and images..."
  docker rm -f pihole
  docker images --format "table {{.ID}} {{.Repository}}:{{.Tag}}" | grep 'pihole/pihole:' | cut -d" " -f1 | xargs docker rmi

  # Remove the certbot deploy hook
  logger "[${WHAT}] Removing certbot deploy hook..."
  /usr/local/bin/python3 ${APKG_PKG_DIR}/CONTROL/settings.py certbot-unregister
fi

exit 0
