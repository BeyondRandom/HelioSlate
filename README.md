# HelioSlate

HelioSlate is a private, local-first monitoring dashboard for a
homeowner-owned SunPower/SunStrong PVS6. It collects authenticated telemetry
from the gateway on the home LAN, preserves real gaps instead of inventing
data, and keeps credentials and history on the Windows host computer.

![HelioSlate overview showing sanitized real household telemetry](docs/images/helioslate-overview.png)

_Sanitized real-system capture; household and device identifiers have been removed._

> [!IMPORTANT]
> HelioSlate is an independent open-source project. It is not affiliated with,
> endorsed by, or supported by SunPower, SunStrong, Maxeon, or Tailscale.

## What it provides

### Dashboard captures (v0.13.8)

HelioSlate’s optional weather tile adds context without becoming a dependency:
cached and unavailable states are explicit. **Array Performance** compares each
panel + microinverter AC-output channel against the household median during
matching recorded daylight intervals, so shared weather and sun-angle changes
are not misread as a single-channel fault.

#### Live energy routing

![Live energy flow and source-aware routing](docs/images/v0.13.8-overview.png)

#### Weather context

![Weather-aware overview](docs/images/v0.13.8-weather.png)

#### Source and destination history

![Source and destination history](docs/images/v0.13.8-history.png)

#### Normalized array performance

![Normalized array performance](docs/images/v0.13.8-array-performance.png)

_All public captures are cropped and redacted; they do not include household
names, gateway addresses, email addresses, serials, access tokens, or live URLs._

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

![HelioSlate rolling seven-day history using sanitized real household telemetry](docs/images/helioslate-history.png)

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

![HelioSlate System Vitals with a virtual battery test environment](docs/images/v0.13.9-virtual-battery.jpg)

_Sanitized virtual-battery test environment; every value in this capture is
illustrative and does not represent a real household or battery installation._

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

![HelioSlate live panel analytics using sanitized real microinverter telemetry](docs/images/helioslate-panels.png)

The same panel cards adapt to a compact, touch-friendly mobile layout:

<img src="docs/images/helioslate-mobile.png" alt="HelioSlate panel analytics on a simulated mobile dashboard" width="390">

## Utility estimates

HelioSlate keeps measured import and export separate from optional financial
estimates. Owners can enter flat import and export rates locally; the dashboard
then shows recorded value and a coverage-normalized 30-day pace. These figures
are estimates, not utility bills, and do not model time-of-use schedules, fixed
charges, netting rules, or annual true-up adjustments.

![HelioSlate grid value estimates using sanitized real household telemetry](docs/images/helioslate-grid.png)

## Optional household access

HelioSlate can use Tailscale Serve for the private read-only dashboard and
Tailscale Funnel for a small public invitation helper. Solar data is never
placed on the public helper. Recipients still need the host's Tailscale machine
share and explicit approval inside HelioSlate.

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
