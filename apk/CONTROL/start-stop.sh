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
      # Docker Hub in /etc/hosts for the download: the NAS may use Pi-hole as its DNS
      # server, which may be stopped. The addresses come from a public DNS server.
      # A host that is already in /etc/hosts is left as it is.
      added=""
      for host in registry-1.docker.io auth.docker.io production.cloudflare.docker.com; do
        if grep -q -E "^[^#]*[[:space:]]${host}([[:space:]]|\$)" /etc/hosts; then
          continue
        fi
        ip=$(nslookup ${host} 1.1.1.1 2>/dev/null | sed -n '/^Name:/,$p' \
          | grep -o -E '([0-9]{1,3}\.){3}[0-9]{1,3}' | head -1)
        if test -n "${ip}"; then
          echo "${ip} ${host}" >> /etc/hosts
          added="${added} ${ip}_${host}"
        fi
      done

      logger "[${WHAT}] Downloading pihole/pihole:${VERSION}..."
      docker-compose pull

      # Remove only the lines added above
      for line in ${added}; do
        sed -i "/^${line%%_*} ${line#*_}\$/d" /etc/hosts
      done
      if ! docker image inspect "pihole/pihole:${VERSION}" >/dev/null 2>&1; then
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
