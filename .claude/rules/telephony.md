---
paths:
  - "infrastructure/pbx/**"
  - "apps/api-gateway/app/services/telephony/**"
  - "apps/api-gateway/app/integrations/asterisk/**"
  - "apps/web/components/telephony/**"
  - "apps/web/components/providers/softphone-provider.tsx"
---
# Telephony rules

- The gateway decides and Asterisk executes. External calls are originated
  over ARI into `outbound-gated` only after `CallService` checks the
  permission and policy (`services/telephony/policy.py`). `from-internal`
  must keep refusing external numbers.
- Trunk choice: default `gateway` device, then `TELEPHONY_STATIC_TRUNK`
  (`dongle:<id>` or a PJSIP endpoint name), else 422 `no_outbound_gateway`.
- Devices are provisioned from PostgreSQL to astdb through ARI
  (`provisioning.py`). Don't add static endpoints to `pjsip.conf`. Trunk
  credentials go in the gitignored `infrastructure/pbx/custom/*.conf`.
- Config files are `envsubst` templates. New variables need an export in
  `docker-entrypoint.sh` and entries in both compose files and `.env.example`.
- ARI events are processed by one leader (`run_as_leader`). Keep handlers
  idempotent: events can repeat after reconnects.
- Be honest in docs and UI: a phone connected to the server cannot place
  cellular calls. Real PSTN access needs a GSM gateway, a USB modem with
  chan_dongle, or an ITSP trunk (see `infrastructure/pbx/README.md`).
- Test with `FakeAri` in `apps/api-gateway/tests/conftest.py`. Never require
  a live PBX in unit or integration tests.
