# SlowVPN — Account Workspace

## Product
A premium account control panel, not a marketing site. The default route is /account. The primary job is to let an authenticated customer understand account identity, subscription state, and whether the network is actually available.

## Art direction
- Editorial product interface: warm mineral paper canvas, deep marine-blue navigation, white utility surfaces, restrained lime action accent, orange/red only for unavailable states.
- DM Sans for UI hierarchy; DM Mono for technical labels and identifiers.
- Distinctive visual: custom vector route map with topographic contours and an explicitly unavailable gateway. It is a product illustration, not a live map or fabricated telemetry.
- Dense but calm layout; asymmetric dashboard composition; 12–15px card radii; precise borders and low-contrast shadows.
- No generic gradients, glassmorphism, neon cyberpunk, decorative 3D blobs, marketing slogans, filler cards, fabricated statistics, or fake connection states.

## Routes
- / and /account: authenticated account workspace; signed-out state offers email and Telegram authentication.
- /servers: configured locations and truthful node state.
- /pricing: current plan and explicit billing availability.
- /support: concise help.
- /admin: owner-only overview.

## Real interactions
- Email login, email registration, six-digit verification, Telegram Mini App auth.
- Refresh profile using GET /api/me.
- Copy actual account reference.
- Logout clears the local bearer token.
- Location list loads from GET /api/servers.
- Admin overview loads from GET /api/admin/overview only for an admin.
- SPA navigation uses delegated click handling and supports browser back/forward.
- Password visibility toggle and accessible auth tabs.
- Connect and payment controls remain disabled until actual infrastructure/provider integrations are live.

## Data integrity
Never display fabricated ping, traffic, uptime, active sessions, device counts, payment history, or successful VPN status. Server online flags are not proof of a working VPN tunnel; the UI labels all unverified nodes offline.

## Responsive and accessibility
Desktop: persistent left rail and asymmetric dashboard grid. Mobile: compact horizontal navigation, stacked cards, no horizontal overflow. Keyboard focus visible, semantic controls, readable contrast, reduced-motion support.
