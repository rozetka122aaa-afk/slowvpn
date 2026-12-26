# SlowVPN Design System

## Product intent
SlowVPN is a transparent account portal for a future private-network service. The interface must never present simulated traffic, latency, purchases, or VPN sessions as real. When infrastructure is missing, show a clear unavailable state.

## Visual direction
- Palette: Deep Fjord #080C13, Harbor Slate #101A25, Tidal Panel #142331, Sea Glass #A6F4D5, Lime Signal #D8FF91, Mist Text #EEF5F2, Muted Alloy #93A8AD.
- Typography: Manrope for display and interface; DM Mono for technical labels, statuses and identifiers.
- Layout: Editorial multi-page shell, generous negative space, thin separators, compact status labels, responsive cards.
- Signature: A translucent six-face CSS 3D prism marked S/, surrounded by orbit lines. Pointer tilt is progressive enhancement and respects reduced-motion preferences.

## Interaction rules
- Navigation uses real route URLs: /, /servers, /pricing, /about, /support, /account, /admin.
- Telegram Mini App authentication is automatic only when signed Telegram initData is present.
- Email signup requires a short-lived one-time code delivered through configured SMTP.
- Admin UI and bot command are restricted to the configured Telegram owner.
- Do not use browser alert/confirm dialogs for product feedback.
- Do not show fake ping, load, session, bandwidth, payment or uptime values.
- Connect/disconnect and purchase actions remain unavailable until a real VPN node and payment provider are integrated.
- All interactive controls must be keyboard reachable and have visible focus.
- Respect prefers-reduced-motion; keep 3D tilt decorative, not required for navigation.

## Responsive behavior
- Desktop: horizontal navigation, two-column hero, three-column information cards.
- Tablet/mobile: compact navigation, stacked hero, one- or two-column cards, no horizontal overflow.
- Preserve readable text contrast and touch-friendly control sizes.