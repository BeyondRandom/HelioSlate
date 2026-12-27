# ruff: noqa: E501
from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, Response

ONBOARDING_LOCAL_PORT = 8767
ONBOARDING_FUNNEL_PORT = 8443


_HTML = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#0b111b">
  <title>HelioSlate private invitation</title>
  <link rel="stylesheet" href="/helper.css">
</head>
<body>
  <main class="shell">
    <header class="brandbar">
      <div class="brand"><span class="sun" aria-hidden="true">☀</span><span><b>HelioSlate</b><small>PRIVATE SOLAR</small></span></div>
      <button id="text-size" class="text-size" type="button" aria-pressed="false">Aa&nbsp; Make text larger</button>
    </header>

    <section id="invalid" class="hero invalid" hidden>
      <p class="eyebrow">Private solar access</p>
      <h1>This invitation is incomplete</h1>
      <p>Ask the household owner to send a new HelioSlate invitation. This page never contains solar information.</p>
    </section>

    <div id="invitation" hidden>
      <section class="hero">
        <p class="eyebrow">You’re invited to</p>
        <h1 id="household">A HelioSlate household</h1>
        <p>Set up one private connection, then request read-only access to this household’s live solar dashboard.</p>
        <div class="privacy"><b>Private by design</b><span>This public helper contains instructions only. Solar data remains on the household host computer.</span></div>
      </section>

      <ol id="steps" class="steps">
        <li>
          <span class="number">1</span>
          <div><small>Install</small><h2>Get Tailscale</h2>
            <p>Tailscale creates the secure connection. Complete these items on the device where you want to view HelioSlate:</p>
            <ul class="substeps"><li>Install or open Tailscale.</li><li>Sign in with <b>your own account</b>—the account you want the household owner to recognize.</li><li>Open Tailscale and make sure its status says <b>Connected</b>.</li></ul>
            <a id="install" class="button secondary" target="_blank" rel="noreferrer">Install Tailscale</a>
          </div>
        </li>
        <li>
          <span class="number">2</span>
          <div><small>Connect</small><h2>Sign in, skip the tutorial, then accept</h2>
            <p>Tap the button below and sign in with the account you want to use. Allow Tailscale to add its VPN configuration if your device asks.</p>
            <div class="detour"><b>If you see “Next, add a second device”</b><ol><li><strong>Do not add a second device</strong> or secondary connection.</li><li>Scroll to the bottom and tap <strong>Skip this introduction</strong> or <strong>Take me home</strong>.</li><li>Return to this HelioSlate page and tap <strong>Accept private connection again</strong>.</li><li>Tailscale should now show the household’s shared computer. Accept that connection.</li></ol></div>
            <a id="accept" class="button secondary" target="_blank" rel="noreferrer">Accept private connection</a>
            <p class="return-note">After accepting the shared computer, return to this page and continue with Step 3.</p>
          </div>
        </li>
        <li>
          <span class="number">3</span>
          <div><small>Request access</small><h2>Open the private dashboard</h2>
            <p>Confirm Tailscale says <b>Connected</b>, then tap below. Opening the dashboard sends your signed-in identity to the household owner and displays a waiting screen.</p>
            <a id="dashboard" class="button primary">Open private dashboard</a>
          </div>
        </li>
        <li>
          <span class="number">4</span>
          <div><small>Owner approval</small><h2>Wait for the household owner</h2>
            <p>The household owner must approve your request from their HelioSlate host. The waiting page checks automatically.</p>
            <div class="success">After approval, the waiting screen becomes the read-only solar dashboard automatically.</div>
          </div>
        </li>
      </ol>

      <section class="help">
        <p class="eyebrow">Need help?</p><h2>Common stopping points</h2>
        <details><summary>Tailscale asks me to add another device</summary><p>That is Tailscale’s introduction—not the household invitation. Scroll down, skip the introduction, return here, and press <b>Accept private connection</b> again.</p></details>
        <details><summary>Tailscale says the private connection expired</summary><p>The one-time Tailscale share is the authority for expiration. Ask the household owner to create a fresh invitation.</p></details>
        <details><summary>HelioSlate will not open</summary><p>Return to Tailscale, confirm it says <b>Connected</b>, then come back and try Step 3 again.</p></details>
        <details><summary>I only see “Waiting for owner approval”</summary><p>Your connection worked. Ask the household owner to open <b>Household access</b> on the HelioSlate host and approve you.</p></details>
      </section>
      <footer>Invited address: <span id="email"></span><br>Solar information stays on the household host.</footer>
    </div>
  </main>
  <script src="/helper.js" defer></script>
</body>
</html>"""


_CSS = """:root {
  color-scheme: dark;
  --bg: #0b111b;
  --panel: #151f2d;
  --line: #9fbbde33;
  --text: #f4f7fa;
  --muted: #c4d0df;
  --gold: #ffd273;
  --mint: #58d6a7;
  --cyan: #79dbf4;
  font: 18px/1.55 system-ui, -apple-system, "Segoe UI", sans-serif;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: radial-gradient(ellipse 90% 620px at 42% 0, #1c3049, transparent), var(--bg);
  color: var(--text);
  overflow-wrap: anywhere;
}
body.large { font-size:calc(1.2rem + 1.5pt); }
.shell { width: min(900px, 100%); min-height: 100vh; margin: auto; padding: 32px 24px 64px; }
.brandbar, .brand { display: flex; align-items: center; gap: 12px; }
.brandbar { justify-content: space-between; margin-bottom: 26px; flex-wrap: wrap; }
.brand span:last-child { display: grid; }
.brand b { font-size: 1.16rem; letter-spacing: -.035em; }
.brand small { font-size: .64rem; letter-spacing: .13em; color: var(--muted); }
.sun, .number { display: grid; place-items: center; width: 48px; height: 48px; }
.sun { border-radius: 14px; color: #172130; font-size: 30px; background: linear-gradient(135deg, #ffe3a1, #ffc351); }
.text-size, .button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  padding: 12px 20px;
  border-radius: 13px;
  border: 1px solid var(--line);
  background: #203148;
  color: var(--text);
  text-align: center;
  font: inherit;
  font-weight: 650;
  text-decoration: none;
  cursor: pointer;
}
.text-size { font-size: .88em; min-height: 44px; padding: 9px 15px; }
.text-size[aria-pressed=true], .button.secondary { color: var(--cyan); border-color: #79dbf44d; background: #79dbf410; }
.button { min-height: 54px; margin-top: 8px; }
.button.primary { color: #141e2b; background: var(--gold); }
.button:hover, .text-size:hover { border-color: var(--cyan); }
:focus-visible { outline: 3px solid var(--cyan); outline-offset: 4px; }
.hero, .steps > li, .help { border: 1px solid var(--line); background: var(--panel); border-radius: 22px; padding: 32px; }
.hero { margin-bottom: 20px; background: linear-gradient(125deg, #21374d, var(--panel) 85%); }
.eyebrow, .steps small {
  color: var(--cyan);
  text-transform: uppercase;
  letter-spacing: .12em;
  font-size: .75em;
  font-weight: 700;
  margin: 0;
}
.hero h1 { font-size: clamp(2em, 6vw, 3.25em); line-height: 1.08; letter-spacing: -.045em; margin: 9px 0 15px; }
.hero p:not(.eyebrow), .steps p, .help p, .privacy span, footer { color: var(--muted); }
.privacy, .success { padding: 16px 18px; border-radius: 14px; border: 1px solid #58d6a738; background: #58d6a70c; color: var(--mint); }
.privacy { margin-top: 22px; display: grid; gap: 4px; }
.steps { display: grid; gap: 16px; list-style: none; margin: 0; padding: 0; }
.steps > li { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 20px; }
.number { font-weight: 700; color: var(--gold); border: 1px solid #ffd2734a; border-radius: 50%; background: #ffd2730d; font-variant-numeric: tabular-nums; }
.steps h2, .help h2 { font-size: 1.5em; line-height: 1.2; margin: 5px 0 14px; letter-spacing: -.035em; text-wrap: balance; }
.substeps, .detour ol { padding-left: 1.3em; margin: 14px 0; }
.substeps li, .detour li { margin-block: 8px; }
.substeps li::marker, .detour li::marker { color: var(--gold); }
.detour { border: 1px solid #ffd27340; border-radius: 16px; background: #ffd27309; padding: 18px 20px; margin: 18px 0; }
.detour > b { color: var(--gold); font-size: 1.05em; }
.detour ol, .return-note, .steps p:last-child { margin-bottom: 0; }
.return-note { font-weight: 600; }
.help { margin-top: 20px; }
.help details { border-top: 1px solid var(--line); }
.help summary { padding: 16px 0; cursor: pointer; font-weight: 620; }
.help summary::marker, .help details[open] summary { color: var(--cyan); }
.help details p { margin-top: 0; }
footer { margin-top: 25px; font-size: .9em; text-align: center; }
.invalid { margin-top: 12vh; }
@media (max-width: 620px) {
  .shell { padding: 20px 14px 48px; }
  .brandbar { margin-bottom: 16px; }
  .text-size, .button { width: 100%; }
  .hero, .help, .steps > li { padding: 21px 18px; border-radius: 18px; }
  .steps > li { display: block; }
  .number { float: left; width: 34px; height: 34px; margin: 0 10px 10px 0; }
  .steps small { display: block; padding-top: 6px; min-height: 44px; }
  .steps h2, .help h2 { font-size: 1.28em; }
  .privacy, .success, .detour { padding: 14px; }
}
@media (prefers-reduced-motion: no-preference) {
  @keyframes arrive { from { transform: translateY(7px); opacity: 0; } }
  .hero, details[open] p { animation: arrive .28s ease-out; }
  .steps > li:first-child { animation: arrive .35s .06s ease-out backwards; }
  .button, .text-size { transition: transform .18s ease, border-color .18s ease; }
  .button:active, .text-size:active { transform: translateY(2px); }
}"""


_JS = r"""(() => {
  const byId = (id) => document.getElementById(id);
  function decodeInvite() {
    try {
      const encoded = location.hash.slice(1);
      if (!encoded || encoded.length > 8192) return null;
      const padded = encoded.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - encoded.length % 4) % 4);
      const value = JSON.parse(decodeURIComponent(Array.from(atob(padded), c => '%' + c.charCodeAt(0).toString(16).padStart(2, '0')).join('')));
      const invite = new URL(value.i);
      const dashboard = new URL(value.d);
      if (value.v !== 1 || typeof value.h !== 'string' || typeof value.e !== 'string' || typeof value.x !== 'string' || invite.protocol !== 'https:' || !invite.hostname.endsWith('tailscale.com') || dashboard.protocol !== 'https:' || !dashboard.hostname.endsWith('.ts.net')) return null;
      return value;
    } catch { return null; }
  }
  function platform() {
    const ua = navigator.userAgent;
    if (/iPad|iPhone|iPod/.test(ua)) return ['iPhone or iPad','https://apps.apple.com/app/tailscale/id1470499037'];
    if (/Android/.test(ua)) return ['Android','https://play.google.com/store/apps/details?id=com.tailscale.ipn'];
    if (/Macintosh|Mac OS X/.test(ua)) return ['Mac','https://tailscale.com/download/mac'];
    if (/Windows/.test(ua)) return ['Windows','https://tailscale.com/download/windows'];
    return ['this device','https://tailscale.com/download'];
  }
  const size = byId('text-size');
  if (localStorage.getItem('helioslate-large-text') === '1') { document.body.classList.add('large'); size.setAttribute('aria-pressed','true'); size.textContent='Aa  Use standard text'; }
  size.addEventListener('click', () => { const large=document.body.classList.toggle('large'); localStorage.setItem('helioslate-large-text',large?'1':'0'); size.setAttribute('aria-pressed',String(large)); size.textContent=large?'Aa  Use standard text':'Aa  Make text larger'; });
  const invite = decodeInvite();
  if (!invite) { byId('invalid').hidden=false; return; }
  byId('invitation').hidden=false;
  byId('household').textContent=invite.h;
  byId('email').textContent=invite.e;
  byId('accept').href=invite.i;
  byId('dashboard').href=invite.d;
  const [name,url]=platform(); byId('install').href=url; byId('install').textContent=`Install Tailscale for ${name}`;
})();"""


def _headers(content_type: str) -> dict[str, str]:
    return {
        "Cache-Control": "no-store",
        "Content-Type": content_type,
        "Content-Security-Policy": (
            "default-src 'none'; style-src 'self'; script-src 'self'; "
            "img-src 'self' data:; connect-src 'none'; base-uri 'none'; "
            "form-action 'none'; frame-ancestors 'none'"
        ),
        "Cross-Origin-Opener-Policy": "same-origin",
        "Cross-Origin-Resource-Policy": "same-origin",
        "Referrer-Policy": "no-referrer",
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
    }


def create_onboarding_app() -> FastAPI:
    app = FastAPI(title="HelioSlate invitation helper", docs_url=None, redoc_url=None)

    @app.get("/helper.css", include_in_schema=False)
    async def helper_css() -> Response:
        return Response(_CSS, headers=_headers("text/css; charset=utf-8"))

    @app.get("/helper.js", include_in_schema=False)
    async def helper_js() -> Response:
        return Response(_JS, headers=_headers("text/javascript; charset=utf-8"))

    @app.get("/{path:path}", include_in_schema=False)
    async def helper_page(path: str) -> HTMLResponse:
        return HTMLResponse(_HTML, headers=_headers("text/html; charset=utf-8"))

    return app
