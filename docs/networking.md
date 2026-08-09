# Host and client networking

HelioSlate 0.2 separates collection from viewing.

## Host mode

An upgraded installation remains a host unless the user explicitly pairs it as
a client. The host is the only node that authenticates to the PVS6 and writes
the authoritative SQLite history. The tray process continues collecting after
all browser tabs close and can start with Windows.

The local dashboard remains on a dynamic loopback HTTP port. A second,
read-only HTTPS listener runs on private interfaces at port `8765`. Its
self-signed certificate and private key are generated once under
`%LOCALAPPDATA%\HelioSlate\network`; clients pin the certificate obtained during
the physical pairing ceremony.

## Client mode

A client installation runs its own loopback UI but does not start a collector.
It proxies snapshot, event, history, and tariff reads to the paired host. The
client access token is stored under `HelioSlate.Server` in Windows Credential
Manager. The PVS credential and certificate never leave the host.

Pairing begins on the host's System page. One active code is valid for ten
minutes and locks after eight failed attempts. Before sending it, the client
inspects the host certificate and the user must compare its complete SHA-256
fingerprint with the host display.

A valid code creates a pending Household Access request; it does not grant data
access. The joining dashboard waits while the host owner approves or denies the
request from the loopback-only UI. Only after approval does the client receive
a read-only credential. Credentials are revocable, expire after 180 days, are
hashed in the host database, and are stored by Windows Credential Manager on
the client. Changing node modes requires an application restart so the LAN
listener and collector lifecycle cannot drift from configuration.

## Installation requirements

`HelioSlate-Setup-<version>.exe` bundles the application runtime and frontend. Household
users do not separately install Python, Node.js, SQLite, or a web server. The
supported target is Windows 10/11 x64. Host and client computers must be on the
same trusted private network, and the Windows firewall must allow the host's
private-network listener on TCP port `8765`.

The listener rejects non-private source addresses even if a firewall or tunnel
misconfiguration makes the port reachable. It requires TLS 1.2 or newer,
disables TLS compression, omits server-identifying headers, limits concurrent
connections, and accepts only an explicit allowlist of read routes after
authorization.

Run the same installer on all Windows computers. Select host mode only on the
computer that should own collection; select client mode everywhere else. The
host should start with Windows and remain signed in. Its tray icon is the
collection-service lifecycle: closing a dashboard tab does not stop collection,
while selecting Exit from the tray does.

## Private remote phone access

Remote browser access uses Tailscale rather than the LAN listener. The launcher
keeps a dedicated HTTP portal on `127.0.0.1:8766`; it is unreachable from the
LAN and is exposed only through private Tailscale Serve HTTPS. The original
LAN source-address and token rules remain unchanged, including rejection of
the `100.64.0.0/10` CGNAT range.

Requests are classified by the local destination port. Tailscale identity
headers are accepted only on the dedicated remote portal and ignored on the
dynamic owner UI and port `8765` LAN listener. Remote API requests require an
approved local membership and are restricted to an explicit GET allowlist.

The owner stages an invitation locally and uses Tailscale machine sharing to
send the network invitation by email. Because a Tailscale machine-share email
can be accepted by a different account, HelioSlate always shows the actual
authenticated login and any mismatch before approval.

No router port is opened. The host remains the only collector and authority.
The remote URL works only while the host, HelioSlate, and Tailscale are online.
