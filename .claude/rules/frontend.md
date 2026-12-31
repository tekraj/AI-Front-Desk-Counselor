---
paths:
  - "apps/web/**"
---
# Web console rules

- Next.js 16: read `node_modules/next/dist/docs/` before touching routing,
  caching, `cacheComponents` or prerendering. Don't rely on memory of older
  versions.
- UI only: data access goes through `lib/api.ts` → gateway `/api/v1`. No
  route handlers, server actions that touch data, DB clients or secrets.
  Only `NEXT_PUBLIC_API_URL` is configurable.
- Pages (`app/(app)/*/page.tsx`) are thin server components exporting
  `metadata` and rendering a client `*-view.tsx`.
- Don't read time or randomness during render (it breaks prerendering).
  Use `useNow()` and deterministic values.
- Don't call setState synchronously inside effects, and don't define
  components inside components (lint enforces both). Derive state, key
  inner forms, or use `useSyncExternalStore`.
- Server state lives in TanStack Query. Realtime handlers invalidate or patch
  query keys. Gate UI with `can(permission)`, but assume the gateway is the
  real check.
- shadcn/ui here uses **Base UI**. Compose with the `render` prop (not
  `asChild`). Set `nativeButton={false}` when a Button renders a Link.
- Keep `lib/types.ts` in sync with gateway schemas.
- Verify with `npx tsc --noEmit && npm run lint`, plus `npm run build` for
  routing or rendering changes.
