#!/bin/sh
# Renders /etc/asterisk-templates/*.conf into /etc/asterisk using environment
# variables, so no credentials are baked into the image.
set -eu

: "${ARI_USERNAME:?ARI_USERNAME is required}"
: "${ARI_PASSWORD:?ARI_PASSWORD is required}"
export ARI_APP="${ARI_APP:-frontdesk}"
export ARI_AI_APP="${ARI_AI_APP:-frontdesk-ai}"
export PBX_RTP_START="${PBX_RTP_START:-10000}"
export PBX_RTP_END="${PBX_RTP_END:-10099}"
export PBX_EXTERNAL_IP="${PBX_EXTERNAL_IP:-}"
export PBX_LOCAL_NET="${PBX_LOCAL_NET:-172.16.0.0/12}"
export PBX_CONTAINER_IP="${PBX_CONTAINER_IP:-$(hostname -i | awk '{print $1}')}"
export PBX_ICE_ADVERTISED_IP="${PBX_ICE_ADVERTISED_IP:-${PBX_EXTERNAL_IP:-$PBX_CONTAINER_IP}}"
export PBX_STUN_SERVER="${PBX_STUN_SERVER:-stun.l.google.com:19302}"
export PBX_RECORD_CALLS="${PBX_RECORD_CALLS:-no}"
export PBX_RING_TIMEOUT="${PBX_RING_TIMEOUT:-30}"
export PBX_FALLBACK_RING="${PBX_FALLBACK_RING:-}"
export PBX_HTTP_ALLOWED_ORIGINS="${PBX_HTTP_ALLOWED_ORIGINS:-}"
export PBX_LOG_LEVEL="${PBX_LOG_LEVEL:-notice,warning,error}"
export PBX_TLS_ENABLED="${PBX_TLS_ENABLED:-no}"
export PBX_TLS_CERT="${PBX_TLS_CERT:-/etc/asterisk/keys/asterisk.crt}"
export PBX_TLS_KEY="${PBX_TLS_KEY:-/etc/asterisk/keys/asterisk.key}"
export DONGLE_ENABLED="${DONGLE_ENABLED:-no}"
export DONGLE_IMEI="${DONGLE_IMEI:-}"
export DONGLE_AUDIO="${DONGLE_AUDIO:-/dev/ttyUSB1}"
export DONGLE_DATA="${DONGLE_DATA:-/dev/ttyUSB2}"

# Optional NAT settings for the PJSIP transports.
if [ -n "$PBX_EXTERNAL_IP" ]; then
  export PBX_NAT_LINES="external_media_address=${PBX_EXTERNAL_IP}
external_signaling_address=${PBX_EXTERNAL_IP}
local_net=${PBX_LOCAL_NET}"
else
  export PBX_NAT_LINES="local_net=${PBX_LOCAL_NET}"
fi

VARS='$ARI_USERNAME $ARI_PASSWORD $ARI_APP $ARI_AI_APP $PBX_RTP_START $PBX_RTP_END
$PBX_NAT_LINES $PBX_STUN_SERVER $PBX_CONTAINER_IP $PBX_ICE_ADVERTISED_IP $PBX_RECORD_CALLS $PBX_RING_TIMEOUT $PBX_FALLBACK_RING
$PBX_HTTP_ALLOWED_ORIGINS $PBX_LOG_LEVEL $PBX_TLS_ENABLED $PBX_TLS_CERT $PBX_TLS_KEY
$DONGLE_IMEI $DONGLE_AUDIO $DONGLE_DATA'

for tpl in /etc/asterisk-templates/*.conf; do
  name=$(basename "$tpl")
  envsubst "$VARS" < "$tpl" > "/etc/asterisk/$name"
done

# chan_dongle (USB GSM modem) is only loaded when explicitly enabled.
if [ "$DONGLE_ENABLED" != "yes" ]; then
  echo "noload => chan_dongle.so" >> /etc/asterisk/modules.conf
  rm -f /etc/asterisk/dongle.conf
fi

# Operator-supplied static trunks (ITSP SIP trunks) can be mounted here.
[ -f /etc/asterisk/pjsip_trunks.conf ] || : > /etc/asterisk/pjsip_trunks.conf
[ -d /etc/asterisk-custom ] && cp -f /etc/asterisk-custom/*.conf /etc/asterisk/ 2>/dev/null || true

chown -R asterisk:asterisk /etc/asterisk /var/lib/asterisk /var/spool/asterisk /var/log/asterisk /var/run/asterisk 2>/dev/null || true

exec "$@"
