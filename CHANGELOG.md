# Changelog

All notable changes to HelioSlate will be documented here.

## 0.13.1 - 2026-08-06

- Added dedicated panel and microinverter health views with conservative,
  evidence-based rolling trend indicators.
- Added interactive crosshair values to the Overview energy chart.
- Fixed synthetic zero endpoints in incomplete history buckets while preserving
  measured zeroes and genuine collection gaps.
- Added the HelioSlate sun favicon and a visible application version in the
  desktop sidebar.

## 0.12.4 - 2026-08-02

- Replaced opaque browser `Failed to fetch` errors with a readable private-network recovery screen.
- Added an **Open Tailscale** link, device-specific installation help, and automatic reconnect messaging.
- Added ten bounded automatic reconnect attempts so stale private pages recover without polling forever.

## 0.12.3 - Initial public preview

- Added authenticated, GET-only PVS6 telemetry collection.
- Added automatic bounded LAN gateway discovery and local owner-credential
  recovery with a manual fallback.
- Added persistent real-data history with explicit collection gaps.
- Added rolling day, week, month, and year views and rich CSV export.
- Added persistent microinverter inventory, interactive panel history, and
  relative-yield analytics.
- Stabilized longer-range relative-yield trends with daylight thresholds and
  daily/weekly integrated comparison buckets.
- Added Windows background collection, notification-area controls, autostart,
  and upgrade-aware packaging.
- Added optional read-only household access through Tailscale Serve, explicit
  owner approval, invitation drafts, and a self-hosted Funnel onboarding helper.
- Added publication safety checks and sanitized documentation fixtures.

This is pre-1.0 software intended for informed testing on homeowner-owned
equipment. Back up local history before upgrading.
