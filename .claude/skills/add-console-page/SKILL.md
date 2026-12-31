---
name: add-console-page
description: Add a new page or module to the Next.js 16 staff console (apps/web) with navigation, permission gating, data fetching via the gateway and realtime updates. Use for new UI sections or major views.
---
# Add a console page

1. Read the relevant guides in `apps/web/node_modules/next/dist/docs/` if you
   touch routing, caching or rendering behaviour.
2. **Route**: create `app/(app)/<name>/page.tsx` as a server component that
   exports `metadata` and returns `<NameView />`. No data fetching there,
   because the shell is prerendered and auth lives on the client.
3. **View**: `components/<name>/<name>-view.tsx` with `"use client"`. Fetch
   with TanStack Query through `lib/api.ts` services. Use stable query keys
   like `["<name>", params]`.
4. **Navigation**: add an entry with its required `permission` to
   `lib/navigation.ts`. The sidebar filters by `can()`. Guard actions inside
   the view with `can()` too.
5. **Realtime**: `useChannel(...)` from the realtime provider, then
   invalidate the query keys.
6. **UI kit**: use components from `components/ui` (shadcn on Base UI: the
   `render` prop, and `nativeButton={false}` for Link buttons), plus
   `sonner` toasts and react-hook-form + zod for forms (key the inner form to
   reset it, don't use setState in effects).
7. **No time or randomness during render**: use `useNow()`.
8. Verify with `npx tsc --noEmit && npm run lint && npm run build`, then open
   the page and check the browser console is clean.
