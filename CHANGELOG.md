# Changelog

All notable changes to HelioSlate will be documented here.

## 0.17.2 - 2026-12-28

- Added weather to Grid exchange and updated Energy flow. Clouds follow estimated winds at covered altitudes. Fog and precipitation follow surface winds.
- Added wet, icy, snowy and nighttime Grid renders, plus frosted surfaces on Overview. Light from power pulses scatters through passing fog on both pages.
- Aligned weather readings and removed the incorrect nighttime forecast message. Forecasts remain visible after sunset.
- Shared weather assets and cached cloud poses across both scenes. Idle cables stop repainting unless there is weather to show.

## 0.17.1 - 2026-12-28

- Show a loading screen while the first readings arrive and preload the artwork used on Overview and Grid. Keep the Overview scene ready between tabs.
- Load the past 24 hours independently of longer reports. Share matching requests across dashboards and reserve capacity for quick reads when reports are busy.
- Keep the last readings visible through a brief connection check failure. Retry automatically and continue to enforce access changes immediately.
- Check the host version before installation, offer a permanent private `/install` link, and reuse the PC dashboard address across restarts when available.

## 0.17.0 - 2026-12-28

- Household owners can request a refresh on approved viewers’ dashboards, copy a fresh private link or email it. Email drafts work without setup. An optional sender supports direct delivery after confirmation.
- Install app checks the version on the host. Home Screen launches keep their standalone window, check for updates and report the running version under Connected dashboards.
- Grid exchange shows a 3D house and tower with animated power lines that follow live import and export.

## 0.16.0 - 2026-12-28

- The sky in Energy flow follows the current local report, including cloud cover, wind, fog, rain, snow and thunderstorms. Daylight and moonlight come from the weather report. Power readings still drive the cables.
- If a private connection fails, tap Reconnect to retry access and load readings. HelioSlate checks again when you return from Tailscale and preserves existing household approvals.
- Home Screen installations save the files needed to show the reconnect screen offline. Access checks and readings still require a live connection.

## 0.15.1 - 2026-12-28

- Helio Arc Display and Helio Arc Text give every dashboard page original lettering. Equal-width digits keep live values aligned.
- The dashboard serves the fonts locally. No external font service or separate installation is required.

## 0.15.0 - 2026-12-28

- Overview now shows a miniature solar array, home and grid tower in daylight or moonlight. Moving lights follow live power levels and reverse when the home draws power from the grid.
- Current weather and the forecast use animated 3D illustrations. Rain falls smoothly, lightning disappears between strikes, and fog and freezing fog have distinct scenes.
- Pause animations freezes both scenes while readings continue to update. The illustrations also respect the device's reduced motion setting.

## 0.14.0 - 2026-12-26

- Redesigned all six dashboard pages, setup, install help and the private
  invitation screens for desktop and mobile.
- Added an illustrated view of solar production and grid flow, with a
  24-hour energy breakdown alongside it on larger screens.
- Added touch and keyboard controls for inspecting charts, a pause button
  for animations and support for the device's reduced-motion preference.
- Updated battery, panel health, grid value and connection displays.
- Removed build computer names and local profile paths from packaged Python
  files and added a privacy check before creating Windows downloads.

## 0.13.10 - 2026-08-31

- Added color-coded export-rate, purchase-rate, and visually emphasized
  simple-average values for the gateway's whole-system lifetime generation.
- Clearly labels all three as hypothetical comparisons rather than recorded
  earnings or savings, and shows the calculation behind each value.
- Preserves explicit unavailable states when the gateway lifetime counter or
  either utility rate has not been provided.
- Corrected the History-page observed collection so it counts every retained
  one-minute bucket instead of being capped by the 24-hour chart payload.

## 0.13.9 - 2026-08-24

- Added conservative battery detection and storage telemetry for charge level,
  signed power, stored energy, backup time, and device-reported operating state.
- Added a Panels-page System Vitals summary for gateway lifetime production,
  microinverter heat-sink temperatures, and battery availability.
- Added an accessible kWh/MWh lifetime-energy switch and simplified thermal and
  no-battery messaging to keep implementation details out of the homeowner UI.
- Added per-channel lifetime energy and heat-sink temperature where the PVS6
  reports them, while keeping unavailable values explicit rather than inferred.
- Preserved lifetime energy and temperature across inventory refreshes and
  legacy history-database upgrades.
- Added a responsive illustrated no-battery state matching HelioSlate's visual
  design.

## 0.13.8 - 2026-08-11

- Added optional local weather conditions and forecast context through Open-Meteo,
  with clear cached and unavailable states instead of silently substituting data.
- Reframed the detailed channel view as **Array performance** and condensed it
  into balanced, readable panel/channel rows with normalized output trends.
- Kept panel and microinverter reporting honest: each row represents the one
  combined AC-output channel exposed by the gateway, with collection gaps kept
  visible rather than inferred.
- Added a bounded session cache with quiet background refresh and range
  preloading for Array Performance, so a returning dashboard can render its
  latest evidence immediately while complete history refreshes in the background.
- Refreshed the public documentation with cropped, redacted live dashboard
  captures for energy flow, weather, history, and normalized array health.

## 0.13.6 - 2026-08-09

- Trimmed the grid-import route to a true 90-degree L so neither its line nor
  its packets extend past the elbow.
- Strengthened the gold, blue, ruby, and green source/receiver borders while
  preserving the existing proportional glow inside each card.
- Kept packet nodes, cycle timing, and phase offsets stable across live power
  updates, preventing visible freezes or synchronized animation restarts when
  packet density changes.

## 0.13.5 - 2026-08-09

- Rebuilt the live energy-flow diagram around source-aware packets: solar energy
  stays gold, imported grid energy stays deep ruby, and exported solar follows
  the complete gold route into the grid receiver.
- Made every packet originate inside its source card and remain constrained to
  the visible route, eliminating particles that appeared to arrive from outside
  the diagram.
- Weighted packet density, route glow, and the home's slow receiver pulse by the
  measured solar-versus-grid contribution instead of using decorative timing.
- Kept the home's resting identity blue, the solar source gold, grid import ruby,
  and grid export green while retaining reduced-motion behavior.

## 0.13.4 - 2026-08-09

- Added an explicit rolling energy-source and destination breakdown so home use
  visibly reconciles as direct solar plus grid import, while generation
  reconciles as direct home use plus grid export.
- Added a compact version of the same accounting to the Overview rolling ledger.
- Reworked the mobile History summary into a compact two-by-two grid and stacked
  the detailed source/destination stories for easier portrait reading.
- Consolidated the mobile live-power readout into one compact color-coded panel
  and added direction-aware, reduced-motion-safe energy packets to Overview.
- Enlarged the Overview source/destination reconciliation for true at-a-glance
  reading and exposed the application version in remote read-only views.
- Replaced the oversized recorded-minutes footer with a compact collection
  summary showing days, hours, minutes, and the exact minute-bucket count.
- Kept every derived value tied to measured ledger totals; missing collection
  intervals remain gaps rather than being estimated.
- Versioned Windows installer and portable archive filenames and synchronized all
  package metadata to prevent stale installers from masquerading as current.

## 0.13.3 - 2026-08-06

- Added a device-aware Install HelioSlate action to desktop and mobile navigation.
- Added native PWA installation support where browsers expose it and clear
  iPhone/iPad Add to Home Screen guidance elsewhere.
- Added dedicated Apple touch, standard PWA, and maskable Home Screen icons.

## 0.13.2 - 2026-08-06

- Removed the duplicate Microinverters page because the PVS exposes one combined
  AC-output channel for each panel/microinverter pair, not independent panel and
  inverter production measurements.
- Clarified the Panels health views so underperformance is treated as a channel
  investigation signal rather than a diagnosis of a specific component.
- Removed stretched partial-bucket endpoint markers that appeared as stray
  hollow dots at the right edge of History charts.
- Cached panel-channel performance by timescale so reopening Panels renders
  immediately, then refreshes quietly on a bounded visible-page cadence.
- Replaced ambiguous "learning baseline" language with the exact recorded-bucket
  requirement and a deterministic recent-versus-earlier yield description.
- Documented the History CSV schema and verified Day, Week, Month, and Year
  exports as parseable CSVs containing both system and panel/microinverter
  channel measurements without filling collection gaps.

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
