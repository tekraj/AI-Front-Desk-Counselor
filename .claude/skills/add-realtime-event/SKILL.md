---
name: add-realtime-event
description: Publish a new domain event from the gateway and deliver it live to the right browsers through Redis Streams and Centrifugo, with channel authorization and UI cache updates. Use when something must update in the console without a refresh.
---
# Add a realtime event

Flow: service → `EventBus.publish` (Redis Stream `fd:events`) →
`RealtimeRelay` → `channels_for(event)` → Centrifugo → `useChannel` in the
browser.

1. **Publish** after the DB commit:
   `await self.events.publish("thing.updated", {"id": str(x.id), ...})`.
   Keep the payload small and JSON-safe (strings for UUIDs and datetimes).
2. **Route** it: add `"thing.updated": _handler` to `ROUTES` in
   `app/realtime/routing.py`, returning channel names from
   `app/realtime/channels.py`.
3. **Authorize**: a new channel name needs a regex rule plus a
   `Permission` in `_RULES` (`channels.py`). Personal data goes to
   `user:<id>`. **Visitor channels** (`chat:session_<id>`) must never receive
   staff-only fields. Add a separate minimal event instead (see
   `chat.session.status`).
4. **Test** routing and authorization in
   `tests/test_rbac_and_channels.py`, and test emission with the
   `stream_events` fixture.
5. **UI**: subscribe with the realtime provider's `useChannel(channel,
   handler)` and call `queryClient.invalidateQueries` or `setQueryData` for the
   affected keys. Global listeners live in
   `components/layout/call-overlays.tsx` (`LiveNotifications`).
