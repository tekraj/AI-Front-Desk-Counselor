# syntax=docker/dockerfile:1
# Lightweight Asterisk PBX (PJSIP + WebRTC + ARI) on Alpine.
# FreePBX was deliberately not used: it needs MariaDB + Apache + PHP and a web
# GUI, while this platform drives the PBX through ARI from the API gateway.
FROM alpine:3.22

RUN apk add --no-cache \
      asterisk asterisk-srtp asterisk-opus asterisk-curl \
      asterisk-sounds-en asterisk-sounds-moh asterisk-chan-dongle \
      gettext tini curl \
 && rm -rf /etc/asterisk/* \
 && mkdir -p /etc/asterisk-templates /var/spool/asterisk/monitor /var/lib/asterisk/keys \
 && chown -R asterisk:asterisk /etc/asterisk /var/lib/asterisk /var/spool/asterisk /var/log/asterisk /var/run/asterisk 2>/dev/null || true

COPY config/ /etc/asterisk-templates/
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh

# 5060 SIP (udp/tcp), 8088 HTTP (ARI + SIP over WebSocket), 8089 HTTPS/WSS
EXPOSE 5060/udp 5060/tcp 8088 8089

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
  CMD asterisk -rx "core show uptime" | grep -q "System uptime" || exit 1

ENTRYPOINT ["/sbin/tini", "--", "/usr/local/bin/docker-entrypoint.sh"]
CMD ["asterisk", "-f", "-U", "asterisk", "-G", "asterisk", "-vvv"]
