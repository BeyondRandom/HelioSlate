# Cloud deployment handoff

The intended public topology is:

`PVS6 -> HelioSlate host -> outbound TLS sync -> HelioSlate cloud -> web/PWA`

The desktop host/client boundary in 0.3 is the device identity foundation for
this topology. A production deployment still needs externally owned resources:

- a public domain such as `app.helioslate.com`;
- a Clerk production application with Google enabled;
- HelioSlate Households representing one owner-controlled solar installation;
- a durable multi-tenant database for systems, memberships, device identities,
  minute aggregates, invitations, and audit records;
- an email-capable invitation configuration;
- hosted runtime secrets and documented rotation procedures.

The host must enroll with a one-time claim code and receive a revocable device
credential. It then makes outbound-only requests, queues while offline, and
uploads idempotent minute records keyed by system and timestamp. PVS
credentials, session cookies, full serials, and raw gateway payloads never
leave the host.

The hosted API must enforce membership and role checks server-side on every
system query. Owners can invite, revoke, and replace hosts; viewers have no
mutation path. Google sign-in establishes identity but does not by itself grant
access to a Household. Email is notification and navigation only. The owner
must open the authenticated Household Access request and complete step-up
verification before approval. Viewers receive read-only membership; only the
recorded owner can approve, deny, invite, revoke, transfer ownership, or replace
a host.
