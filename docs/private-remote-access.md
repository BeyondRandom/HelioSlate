# Private remote access

## Host setup

1. Install Tailscale on the HelioSlate host and sign in as the household owner.
2. Open HelioSlate **Household Access**.
3. Complete the private Tailscale Serve setup shown there. The dashboard stays
   private at `https://<computer-name>.<tailnet>.ts.net` and forwards only to
   the loopback portal on port `8766`.
4. Select **Enable household website**. HelioSlate starts its instruction-only
   helper on loopback port `8767` and asks Tailscale Funnel to expose it on
   public HTTPS port `8443`.
5. If Tailscale opens a consent page, enable Funnel for this device, return to
   HelioSlate, and select **Enable household website** again.
6. Confirm that Household Access shows the computer-specific invitation URL:
   `https://<computer-name>.<tailnet>.ts.net:8443`.

Funnel is public, but only the onboarding helper is routed through it. The
private dashboard and solar APIs are not part of the helper application. No
router port forwarding is required.

## Choose invitation delivery

For the recommended no-credential path, open the host in Tailscale
**Machines**, select **Share**, choose **Copy invite link**, and paste that link
beside the intended recipient in HelioSlate. Create a fresh single-use share
for each person.

For automatic link creation:

1. In the Tailscale admin console, open **Settings -> Keys**.
2. Under **API access tokens**, select **Generate access token**.
3. Choose an expiration from 1-90 days and name it
   `HelioSlate invitation automation`.
4. Copy the token into **Household Access -> Secure onboarding setup** and
   select **Enable automatic invites**.

Tailscale currently rejects machine-share creation from trust-credential OAuth
tokens, even when **Device Invites -> Write** is selected. That OAuth setup can
still discover devices, but it cannot create a share. A user-owned API access
token grants broader access and expires, so HelioSlate keeps it in Windows
Credential Manager and clearly requests replacement when needed.

## Invite a viewer

1. Enter the expected email under **Add a household viewer**.
2. Paste the single-use Tailscale share link unless automatic invitations are
   enabled.
3. Select **Create secure invitation**.
4. Choose Gmail, Outlook, Yahoo Mail, the default mail app, or copy the message.
   New invitations open as drafts. Review the message and send it yourself.
5. Review the populated message and press **Send**.
6. The recipient opens the public helper, installs Tailscale, signs in with
   their own account, skips Tailscale's optional second-device introduction,
   and returns to the helper.
7. They select **Accept private connection** again, accept the shared host, and
   then select **Open private dashboard**.
8. Their dashboard remains at **Waiting for owner approval** with no telemetry.
9. On the host, compare their authenticated email with the invitation and
   select **Approve read-only** or **Deny**.

## Update an approved viewer

On the host, open **Household access → Household viewers**. Choose a person.

- **Refresh access** asks that viewer’s open dashboards running 0.17.0 or
  later to load the current app when they next check in. A suspended phone
  can check in when the viewer brings it back to the foreground.
- **Copy fresh link** creates a unique private address that skips an older
  saved page. The link contains no account details or sign-in credentials.
  It still requires the correct Tailscale connection and an approved account.
- **Email link** previews a message addressed to the viewer’s approved login.
  Choose a mail app and send the draft, or use **Set up direct email** to
  store an SMTP app password in Windows Credential Manager. Direct delivery
  uses TLS and requires **Send now** for each message. **Remove sender**
  clears the stored credential.

If the phone has an older app, open a fresh link in Safari on iPhone or
Chrome on Android with Tailscale connected. **Install app** verifies the
version with the host. On iPhone, choose **Share → Add to Home Screen** and
leave **Open as Web App** on if shown. On Android, choose **Install** when
offered. Test the new icon before removing an older one.

Under **Connected dashboards**, updated devices report the app version and
whether they opened in a browser or as a Home Screen app. A refresh preserves
the household approval. It cannot repair a disconnected Tailscale account.

**Install latest version** opens the private dashboard at `/install`. Bookmark
this address or share it with an approved viewer. It always asks the host for
the current version. A phone running a copy from before 0.17.0 may need to
open this link directly. The host cannot change a page that is offline.

If Safari cannot establish a secure connection even when the PC responds
to Tailscale Ping, check the private address and Tailscale DNS settings.
On iPhone, [iCloud Private Relay](https://support.apple.com/en-us/102022)
can affect access. Test with it temporarily disabled and restore the setting
after the test. If only that test works, see the
[Tailscale discussion of iPhone DNS routing](https://github.com/tailscale/tailscale/issues/21677).
The phone's network administrator manages that setting. Revoking a viewer
will not resolve a connection failure before sign-in.

## Revoke access

1. Select **Revoke** beside the person in HelioSlate Household Access.
2. Revoke the machine share from the Tailscale Machines page.

HelioSlate revocation blocks the next API request. Removing the Tailscale share
also removes private network reachability.

## Disable the public helper

Use **Disable household website** in Household Access. HelioSlate removes the
port `8443` Funnel route but leaves the private dashboard's Serve route intact.
Previously sent helper links stop loading; approved private viewers keep their
existing dashboard access.

## Recovery

The owner identity is held in `%LOCALAPPDATA%\HelioSlate\access.db`. HelioSlate
will not silently replace it when another account signs into Tailscale. Owner
recovery requires access to the Windows host and an explicit, audited reset.
