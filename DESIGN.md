# SlowVPN Design System

## Product intent
SlowVPN is a transparent account portal for a future private-network service. The interface must never present simulated traffic, latency, purchases, or VPN sessions as real. When infrastructure is missing, show a clear unavailable state.

## Visual direction
- Palette: Chalk Paper #EFEEE8, Porcelain #F8F7F2, Graphite Ink #1C2427, Signal Vermilion #E85C3B, Deep Slate #202A2E, Sea Glass #B9D9CB, Muted Alloy #687276.
- Typography: Manrope for display and interface; DM Mono for technical labels, statuses and identifiers.
- Layout: restrained technical editorial system. Paper-like canvas, crisp hairline rules, square-cornered surfaces, compact technical metadata, large typographic statements and generous spacing.
- Signature: an illustrated route schematic connecting device, gateway and network. It is explicitly labeled conceptual / not live data; it must never imply an active VPN tunnel.
- Avoid: glassmorphism, generic neon gradients, floating dashboard cards, decorative 3D cubes, fake telemetry, and ornamental motion without meaning.

## Interaction rules
- Navigation uses real route URLs: /, /servers, /pricing, /about, /support, /account, /admin.
- Telegram Mini App authentication is automatic only when signed Telegram initData is present.
- Email signup requires a short-lived one-time code delivered through configured SMTP.
- Admin UI and bot command are restricted to the configured Telegram owner.
- Do not use browser alert/confirm dialogs for product feedback.
- Do not show fake ping, load, session, bandwidth, payment or uptime values.
- Connect/disconnect and purchase actions remain unavailable until a real VPN node and payment provider are integrated.
- All interactive controls must be keyboard reachable and have visible focus.
- Respect prefers-reduced-motion; decorative visuals must not be required for navigation.

## Responsive behavior
- Desktop: horizontal navigation, split editorial hero, three-column information cards.
- Tablet/mobile: compact navigation, stacked hero and one-column cards, no horizontal overflow.
- Preserve readable text contrast and touch-friendly control sizes.
