#!/usr/bin/env sh
# SPDX-License-Identifier: MIT
#
. /usr/local/AppCentral/cappysan-pi-hole/.env.install
cd ${APKG_PKG_DIR:-/nonexistent} || exit 1
. ${APKG_PKG_DIR}/env

case $1 in
  start)
    logger "[${WHAT}] Starting docker container..."
    touch "${APKG_PKG_DIR}/active"
    ./CONTROL/start-hook.sh || exit 1

    cd ${APKG_PKG_DIR:-/nonexistent} || exit 1
    # Pi-hole may be the DNS server of the NAS: download the image while the current
    # container still runs, and only replace the container once the image is there.
    . ./version
    if ! docker image inspect "pihole/pihole:${VERSION}" >/dev/null 2>&1; then
      logger "[${WHAT}] Downloading pihole/pihole:${VERSION}..."
      if ! docker-compose pull || ! docker image inspect "pihole/pihole:${VERSION}" >/dev/null 2>&1; then
        # The current container, if any, is left running
        logger "[${WHAT}] Error: could not download pihole/pihole:${VERSION}, container not replaced."
        exit 1
      fi
    fi
    # start: replaces the container when its image or settings changed
    # restart: always replaces it, for example for a renewed certificate
    if test "x$2" = "xforce"; then
      docker-compose up -d --force-recreate
    else
      docker-compose up -d
    fi
    ;;

  stop)
    # Upgrade: the container keeps running, so the DNS server stays available while
    # the new version downloads its image. The new version replaces the container.
    if test "x${APKG_PKG_STATUS}" = "xupgrade"; then
      exit 0
    fi
    logger "[${WHAT}] Stopping docker container..."
    rm -f "${APKG_PKG_DIR}/active"

    cd ${APKG_PKG_DIR:-/nonexistent} || exit 1
    docker-compose down
    ;;

  restart)
    # Without stopping first: the container is replaced only once the image is there
    ./CONTROL/start-stop.sh start force
    ;;

  *)
    echo "usage: $0 {start|stop|restart}"
    exit 1
    ;;
esac

exit 0
