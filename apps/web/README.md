# FrontDesk web console (Next.js)

The staff console and the embeddable website chat widget. **UI only:** it
never talks to PostgreSQL and has no API routes. All data comes from the API
gateway (`/api/v1`), and live updates come from Centrifugo with tokens the
gateway issues.

> This project uses **Next.js 16**, whose APIs and conventions differ from
> older versions. Read the bundled docs in `node_modules/next/dist/docs/`
> before changing routing, caching or rendering (see `AGENTS.md`).

## Run

```bash
cp .env.example .env.local      # NEXT_PUBLIC_API_URL=http://localhost:8000
npm install
npm run dev                     # http://localhost:3000  (or `make web` from the repo root)
npm run lint && npx tsc --noEmit
npm run build                   # standalone output, used by the Dockerfile
```

`NEXT_PUBLIC_API_URL` is inlined at **build** time. Leave it empty in
production, where Caddy serves the UI and the API on one origin. The
Centrifugo and SIP WebSocket URLs are not configured here: the gateway
returns them with the realtime and device credentials.

## Structure

```
app/
  layout.tsx            fonts, theme, React Query, tooltips, toaster
  login/                sign-in (zod form, safe ?next= redirect)
  (app)/                authenticated shell; one folder per page:
    dashboard users documents chat frontdesk calls monitoring speech devices system account
  widget/chat/          visitor chat page loaded in an iframe by public/widget.js
components/
  providers/            auth, realtime (centrifuge-js), softphone (sip.js), theme, query
  layout/               sidebar (permission-filtered), topbar, call overlays (incoming dialog, active call bar)
  <feature>/            one folder per page (views, dialogs, tables)
  ui/                   shadcn/ui components (Base UI primitives: use the `render` prop, not `asChild`)
lib/
  api.ts                fetch wrapper: bearer token, refresh-on-401, upload progress, typed services
  types.ts              API types (mirror the gateway's Pydantic schemas)
  navigation.ts         sidebar entries + required permissions
hooks/                  use-now (shared clock), use-mobile
public/widget.js        third-party embed loader
```

## Conventions

- **Pages** are thin server components (metadata) that render a client
  `*-view.tsx`. The `(app)` shell prerenders, and auth is restored on the
  client from the refresh cookie. `apiFetch` waits for that restore before
  making authenticated calls.
- **Auth state** comes from the in-memory token store
  (`useSyncExternalStore`). Access tokens are never written to
  localStorage.
- **Server state** uses TanStack Query. Realtime events call
  `invalidateQueries` or `setQueryData` rather than keeping parallel state.
- **Permissions:** use `can("calls:monitor")` from the auth provider to hide
  UI. The gateway still enforces everything.
- **Time:** never call `Date.now()` during render, because prerendering
  forbids it. Use `useNow()`.
- **Forms:** react-hook-form + zod. Password rules match the gateway: at
  least 10 characters, with upper, lower and a digit.
- **Widget:** `/widget/*` is the only route allowed in a frame
  (`next.config.ts` headers).

## Softphone

`SoftphoneProvider` registers the user's `webrtc` device with sip.js
(`Web.SessionManager`) over the SIP WebSocket. Microphone access needs HTTPS
or `localhost`. Incoming calls raise the global dialog, and click-to-call
goes through `POST /api/v1/calls` (which the gateway authorizes), not through
direct SIP dialing.
