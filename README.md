# HelioSlate

HelioSlate is a local solar dashboard for homeowners with a SunPower or
SunStrong PVS6. A Windows PC collects readings from your gateway over the
home network and stores your history locally.

**[Download HelioSlate for Windows](https://github.com/BeyondRandom/HelioSlate/releases/latest)** · [What’s new in 0.17.2](docs/releases/0.17.2.md) · [Installation](#windows-installation)

[![Weather preview showing power pulses lighting up fog, clouds drifting above the solar array, snow and a thunderstorm](docs/images/v0.17.2-weather.webp)](https://github.com/BeyondRandom/HelioSlate/releases/download/v0.17.2/HelioSlate-Weather-0.17.2.mp4)

[Download the 15-second weather preview (MP4, 50 fps)](https://github.com/BeyondRandom/HelioSlate/releases/download/v0.17.2/HelioSlate-Weather-0.17.2.mp4)

_The preview and screenshots use simulated readings and weather. The Panels example includes a virtual battery._

> [!IMPORTANT]
> HelioSlate is an independent open-source project. It is not affiliated with,
> endorsed by, or supported by SunPower, SunStrong, Maxeon, or Tailscale.

## What it provides

Follow the lights in **Energy flow** and **Grid exchange**. Gold shows
solar power flowing to your home. Green shows surplus power going to the
grid, and coral shows power coming in from the grid.

Both scenes use the current conditions shown alongside the four-day forecast.
Clouds drift with estimated winds at different heights. In fog, each pulse
lights up the mist around the wire. Snow and ice illustrate local conditions.
HelioSlate cannot measure snow on individual panels. The sky stays neutral
when a current report is unavailable.

![Overview with energy flow, past 24-hour totals, a production chart and local weather](docs/images/v0.17.2-overview.jpg)

You can pause animations while readings keep updating. On a phone, use
the bottom navigation to switch pages and touch a chart to inspect a reading.
Charts also support keyboard controls.

HelioSlate includes original Helio Arc lettering for headings,
readings and controls. Both typefaces load from your HelioSlate host.

- Live solar production, household consumption, import, and export flow.
- Rolling day, week, month, and year history based only on observed intervals.
- Persistent per-microinverter inventory, one-minute panel history, comparative
  yield, and interactive inspection.
- Optional local weather conditions and short forecast context from Open-Meteo,
  with clearly labelled cached and unavailable states.
- Array Performance views that compare each panel/microinverter AC-output
  channel with the household fleet during the same observed daylight intervals.
- Rich CSV exports for system and panel measurements.
- A lightweight background collector with a Windows notification-area icon.
- Optional read-only household access through Tailscale without router port
  forwarding.
- A self-hosted invitation helper published through an optional Tailscale
  Funnel; the public helper contains instructions but no solar telemetry.

![History with energy totals and a time series of recorded readings](docs/images/v0.14.0-history.jpg)

### History CSV exports

The **Export Day/Week/Month/Year CSV** button downloads the selected rolling
window using the same bucket size as the visible chart. Each standards-compliant
CSV contains:

- `system` rows for observed solar production, household use, grid import, grid
  export, and coverage;
- `panel` rows for every known panel/microinverter AC-output channel, including
  its masked serial, model, observed energy, household-median channel energy,
  relative yield, and observed sample minutes; and
- explicit blank measurements and notes where HelioSlate did not collect data.

On the supported PVS6 interface, a panel and its attached microinverter are
reported as one combined AC-output channel. HelioSlate therefore cannot export
independent panel-only and microinverter-only production measurements, and the
CSV does not pretend that it can. Current inventory temperature is also omitted
because historical temperature samples are not presently stored.

## Compatibility

HelioSlate is currently tested with a homeowner-owned PVS6 that exposes the
authenticated Varserver interface used by supported SunPower/SunStrong
firmware. Other gateways and vendor-cloud integrations are not currently
supported.

Setup scans only bounded private IPv4 subnets. It checks a public firmware
signature without a credential, lets the owner approve the gateway's TLS
certificate, and then attempts to derive and verify the required five-character
owner credential locally. If automatic identification is unavailable, the UI
provides a manual recovery guide.

## Privacy and safety

- Production PVS traffic is GET-only; mutation queries cannot be represented by
  the transport.
- The gateway certificate is explicitly pinned before authentication.
- The five-character PVS credential and optional Tailscale credential are held
  by Windows Credential Manager, not project files.
- History, membership, and configuration remain under
  `%LOCALAPPDATA%\HelioSlate` on the host computer.
- Fixture/preview telemetry is never stored as live history.
- Missing collection time remains missing and is never filled with inferred
  curves.
- Remote household identities receive no telemetry before explicit owner
  approval and are restricted to read-only routes afterward.
- The publication build fails if tracked files contain common credentials,
  private keys, live-looking Tailscale hostnames, personal home-directory
  paths, non-example email addresses, or runtime databases/certificates.

Read [Security](SECURITY.md), [Privacy](docs/privacy.md), and the
[PVS protocol boundary](docs/pvs-protocol.md) before deploying or contributing.

## Windows installation

Download the latest `HelioSlate-Setup-<version>.exe` from the repository's Releases page and run it
on the Windows 10 or Windows 11 x64 computer that will stay on and collect data.
The packaged installer includes the application runtime; Python, Node.js, and a
separate database server are not required on the household computer.

During first-time setup:

1. Name the household solar system.
2. Let HelioSlate search the private LAN for the PVS6, or enter its local
   address manually.
3. Review and approve the local gateway certificate fingerprint.
4. Let HelioSlate authenticate automatically. If the gateway does not expose
   the required identity, follow the on-screen guide to enter the final five
   characters of the PVS gateway serial.
5. Keep **Start with Windows** enabled if the computer should collect after
   login even when no dashboard tab is open.

The host must be awake and signed in for collection and remote dashboards to
remain available.

## System vitals and optional storage

The Panels page shows the PVS6 gateway's whole-system lifetime production
counter, reported microinverter heat-sink temperatures, and optional battery
telemetry. When storage is detected, HelioSlate can show charge level, current
power, stored energy, estimated backup time, and the gateway-reported operating
state. Systems without storage receive an explicit no-battery state instead of
zero-filled gateway placeholders being presented as hardware.

![Panels page showing lifetime production, microinverter temperatures and a simulated battery](docs/images/v0.14.0-panels.jpg)

## History semantics

- **Day:** rolling 24 hours, stored in one-minute energy buckets.
- **Week:** rolling 7 days, displayed as hourly energy buckets.
- **Month:** rolling 30 days, displayed as measured daily totals.
- **Year:** rolling 365 days, displayed as measured weekly totals.

Panel relative yield compares the integrated panel output with the aligned
household-panel median only where both values were actually collected:

```text
relative yield = sum(panel watts) / sum(aligned median-panel watts)
```

A recurring deficit may suggest shade, debris, orientation differences, or a
hardware issue, but the ratio alone does not diagnose a cause.

For a legible comparison, the panel trend uses 15-minute daylight-energy
buckets in Day view, daily yield points in Week and Month views, and weekly
yield points in Year view. Near-zero dawn/dusk medians and under-observed
buckets are excluded instead of being allowed to create unstable ratios.

### On a phone

<img src="docs/images/v0.17.2-mobile-overview.jpg" alt="Mobile Overview showing energy flow, the daily summary and bottom navigation" width="390">

## Utility estimates

HelioSlate keeps measured import and export separate from optional financial
estimates. Owners can enter flat import and export rates locally; the dashboard
then shows recorded value and a coverage-normalized 30-day pace. These figures
are estimates, not utility bills, and do not model time-of-use schedules, fixed
charges, netting rules, or annual true-up adjustments.

The lifetime comparison values all reported generation at the saved export
rate, the import rate and the simple average of the two rates. It shows how
the rates affect the estimate. Actual earnings depend on how much energy
went to the grid and the rates in effect at the time.

![Grid exchange showing imported power in freezing fog, utility rates and lifetime estimates](docs/images/v0.17.2-grid.jpg)

## Optional household access

HelioSlate can use Tailscale Serve for the private read-only dashboard and
Tailscale Funnel for a small public invitation helper. Solar data is never
placed on the public helper. Recipients still need the host's Tailscale machine
share and explicit approval inside HelioSlate.

In **Household access → Household viewers**, the owner can refresh an
approved viewer’s open dashboards or copy or email a fresh private link.
For older installations, open the link on the phone and choose **Install
app**. HelioSlate verifies the version with your PC before installation.
On iPhone, leave **Open as Web App** enabled for a standalone window.

If the Home Screen app cannot connect, open Tailscale from its own icon.
Confirm the invited account is connected, then return to HelioSlate and
tap **Reconnect**. The button checks the connection and household approval
again. On an iPhone with an older shortcut, open the private address from
**Overview → Family shortcut** in Safari to get the latest dashboard.
If Safari works and the old icon still fails, add the working page to the
Home Screen again. Keep the existing viewer approval.

See [Private remote access](docs/private-remote-access.md) for the complete
owner and recipient flow, security boundaries, and Tailscale limitations.

## Development

Requirements:

- Windows 10 or Windows 11
- Python 3.12
- Node.js 24 or a compatible current Node release

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,build]"
npm.cmd --prefix frontend install
npm.cmd --prefix onboarding install
.\.venv\Scripts\python.exe -m pytest
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
npm.cmd --prefix onboarding test
.\.venv\Scripts\python.exe -m helioslate.launcher
```

Build the Windows installer with:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_windows.ps1
```

The build runs the publication-safety scanner before producing artifacts.

## Documentation

- [Architecture](docs/architecture.md)
- [Networking](docs/networking.md)
- [Private remote access](docs/private-remote-access.md)
- [Security model](docs/security.md)
- [Privacy and local data](docs/privacy.md)
- [Troubleshooting](docs/troubleshooting.md)
- [Packaging](docs/packaging.md)

## Contributing

Contributions and carefully redacted hardware-compatibility reports are
welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening an issue or pull
request. Never post PVS credentials, full serials, MAC addresses, certificates,
account emails, household telemetry, API tokens, or live private URLs.

HelioSlate is licensed under the [MIT License](LICENSE).
