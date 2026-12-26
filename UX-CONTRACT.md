# SlowVPN UX Contract

## Default workflow
The default entry point is the account dashboard at `/account`. The root route resolves to the same dashboard. Authentication is the only unauthenticated dashboard state.

## Navigation
- Overview: account dashboard and service availability.
- Locations: configured locations, each with an explicit verified/offline state.
- Subscription: current plan and whether billing is enabled.
- Help: concise support guidance.
- Admin: visible only to administrators and protected by server authorization.

## Dashboard states
- Loading: stable content placeholder; do not flash fabricated values.
- Signed out: email/Telegram authentication.
- Signed in: identity, email verification, plan/expiry, account reference, notifications.
- VPN unavailable: connect control is disabled and the missing node is explained.
- Refresh: reload profile from `GET /api/me`; preserve page and show success/error feedback.
- Logout: clear local bearer token and return to sign-in.

## Data integrity
Render only values returned by the API. Never invent device counts, sessions, traffic, latency, server uptime, billing status, payment history, or successful VPN connection state. The current API does not support device management, password changes, subscription purchase, or VPN tunnel control; do not present inert controls for them.

## Responsive behavior
Desktop uses a persistent sidebar. Mobile uses a compact horizontal navigation. Panels stack without horizontal page overflow.

## Accessibility
Use semantic anchors for navigation and buttons for actions. All controls need visible focus, meaningful labels, and touch-friendly dimensions. Respect reduced-motion preferences.
