Optional Asterisk overrides mounted read-only at /etc/asterisk-custom.
Any `*.conf` placed here is copied over the rendered configuration at
container start, e.g. `pjsip_trunks.conf` for an ITSP SIP trunk
(see ../README.md and pjsip_trunks.conf.example).
