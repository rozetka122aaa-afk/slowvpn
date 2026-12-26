# SlowVPN — Product UI

## Product purpose
SlowVPN is an account control surface, not a marketing website. The default route is the authenticated account dashboard. Users come here to inspect their account, understand access availability, view their plan, browse configured locations, and sign out.

## Visual system
- Canvas: near-black green charcoal #101614; panels #171F1C and #1C2622; borders #2A3731.
- Text: #EDF2E9; muted #8B9A90; signal acid #C5F36A; unavailable/error #F07865.
- Typography: Manrope for interface hierarchy; IBM Plex Mono for operational labels, identifiers and state.
- Layout: compact operational console with a persistent left navigation on desktop and a horizontal compact navigation on mobile. Dense but breathable panels, square/4px corners, hairline borders.
- Signature: a physical-feeling network path made from three labelled nodes and a broken route segment. It communicates a real unavailable gateway state, never a live connection.
- Avoid: marketing hero sections, project-story copy, generic gradient blobs, glassmorphism, floating decorative cards, fake maps, decorative 3D, fake latency/traffic/uptime, oversized slogans.

## Information architecture
- / and /account: account dashboard (default product entry point).
- /servers: configured location directory with truthful offline state.
- /pricing: current plan and billing availability.
- /support: concise account and connectivity help.
- /admin: owner-only operational user overview.

## Interaction contract
- Dashboard refresh fetches /api/me and rerenders from returned data.
- Copy account ID copies the actual profile ref.
- Logout clears the local bearer token and returns to account sign-in.
- Location refresh fetches /api/servers; location states are rendered offline until verified by infrastructure.
- Telegram Mini App authentication uses signed initData; email signup requires SMTP email verification.
- Connect and purchase remain disabled until a real VPN node and payment provider are integrated. Never simulate successful actions.
- Admin overview renders only fields actually returned by /api/admin/overview.
- Every action must have a real effect; do not ship decorative/inert controls.
- No fabricated devices, sessions, data usage, traffic, latency, payment history, or online states.

## Responsive and accessibility
- Desktop: fixed-width sidebar, fluid content, two-column operational dashboard.
- Tablet: sidebar narrows and dashboard stacks.
- Mobile: horizontal scrollable nav, one-column panels, touch-sized controls.
- Keyboard-visible focus, semantic links/buttons, readable contrast, reduced-motion support.
