# ADR-003: LAN exposure, with only the token-guarded ingest endpoint reachable from the LAN

Date: 2026-12-17
Status: accepted
Decided by: Claude, within the approved requirements

## Context

The phone must POST to the Mac, so the server has to bind `0.0.0.0` instead of `127.0.0.1`.
Today `/api/cmd` relays any JSON to any IP over UDP, and the notification feed holds private
text such as messages and OTPs. [[01-requirements]] says notification content must never
leak, and that only the phone may post.

## Options considered

- **Bind 0.0.0.0 with every route open on the LAN.** This is simple, but any device on the
  WiFi could read the feed and use `/api/cmd` as a UDP relay.
- **Bind 0.0.0.0 with routes split by caller.** Only `POST /api/notify` answers LAN clients,
  and it needs a shared token. Every other route needs a loopback client IP and a loopback
  Host header (which also blocks DNS rebinding from a web page).
- **Two listeners** (one on 127.0.0.1, one on the LAN with ingest only). This is the same
  protection with more moving parts.

## Decision

Bind `0.0.0.0`. `is_local()` gates every route except `POST /api/notify`. Ingest takes a
token from `BEDSIDE_TOKEN` or `~/.config/bedside-dash/token`, compared in constant time. Its
size is capped and its fields are truncated.

## Why

The LAN can only write notifications in and can never read them out or reach the bulb
relay. That is the smallest exposure that still lets the phone reach the Mac.

## Cost of reversing

It is low. This is an allow-list inside one handler. The signals to tighten it (TLS,
per-device tokens) are the Mac moving onto an untrusted network, or a guest WiFi sharing the
LAN.

## Consequences

- The token travels as plain HTTP on the home LAN. A device on the same WiFi could sniff it
  and post fake notifications, but it could not read the real ones. This is accepted for the
  prototype.
- The macOS firewall will prompt for python3 incoming connections the first time, and it
  must be allowed.
- The dashboard has to be opened at `127.0.0.1` or `localhost`, not at the LAN IP.
- 2026-12-17: remote ingest through a Cloudflare Tunnel was considered and rejected for v1,
  because Cloudflare would see notification content. Tailscale is the preferred route if
  remote access is ever needed. See "Deliberately deferred" in [[02-architecture]].
