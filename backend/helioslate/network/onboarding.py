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
  <meta name="theme-color" content="#0a1116">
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


_CSS = """:root{color-scheme:dark;--bg:#080e12;--panel:#121a20;--panel2:#182229;--line:#2d3b44;--text:#f4f7fa;--muted:#b7c4cf;--gold:#f6c953;--mint:#58d5ad;--cyan:#72d8ed;--danger:#ff8394;font:18px/1.55 Inter,Segoe UI,Arial,sans-serif}*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 50% 0,#162128 0,#080e12 44%);color:var(--text)}body.large{font-size:calc(1.2rem + 1.5pt)}.shell{width:min(940px,100%);min-height:100vh;margin:auto;padding:30px 28px 70px}.brandbar{display:flex;align-items:center;justify-content:space-between;gap:20px;margin-bottom:28px}.brand{display:flex;align-items:center;gap:13px}.brand span:last-child{display:grid}.brand b{font-size:1.15rem}.brand small{color:var(--muted);font-size:.67rem;letter-spacing:.16em}.sun{display:grid;place-items:center;width:48px;height:48px;border-radius:14px;background:var(--gold);color:#15202a;font-size:30px}.text-size,.button{min-height:54px;border:1px solid #53636e;border-radius:15px;background:#202b33;color:var(--text);font:inherit;font-weight:750;padding:13px 21px;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;justify-content:center}.text-size:hover,.button:hover{border-color:var(--cyan);transform:translateY(-1px)}:focus-visible{outline:4px solid var(--cyan);outline-offset:3px}.hero,.help,.steps>li{border:1px solid var(--line);border-radius:25px;background:rgba(18,26,32,.96)}.hero{padding:40px 42px;margin-bottom:26px}.eyebrow,.steps small{margin:0;color:var(--mint);font-size:.77rem;font-weight:850;letter-spacing:.17em;text-transform:uppercase}.hero h1{font-size:clamp(2.4rem,7vw,4.5rem);line-height:1.05;margin:8px 0 17px}.hero>p:last-of-type{max-width:690px;color:var(--muted);font-size:1.12rem}.privacy{display:grid;gap:3px;margin-top:25px;padding:17px 19px;border-left:4px solid var(--mint);border-radius:7px 15px 15px 7px;background:#17262a}.privacy span,.steps p,.help p,footer{color:var(--muted)}.notice{display:flex;gap:10px;flex-wrap:wrap;padding:18px 21px;border-radius:15px;margin:20px 0}.notice.error{border:1px solid rgba(255,131,148,.5);background:rgba(255,131,148,.1)}.steps{display:grid;gap:22px;list-style:none;padding:0;margin:0}.steps>li{display:grid;grid-template-columns:62px 1fr;gap:20px;padding:32px}.number{display:grid;place-items:center;width:56px;height:56px;border:2px solid #4e606b;border-radius:50%;color:var(--gold);font-size:1.35rem;font-weight:850}.steps h2,.help h2{font-size:1.75rem;line-height:1.2;margin:6px 0 13px}.steps p{font-size:1.05rem}.substeps{padding-left:25px;color:var(--text);margin:18px 0}.substeps li{margin:8px 0}.button{margin-top:14px}.button.primary{background:var(--gold);border-color:var(--gold);color:#121a20}.detour{margin:22px 0;padding:23px;border:2px solid var(--gold);border-radius:18px;background:rgba(246,201,83,.09)}.detour>b{display:block;color:var(--gold);font-size:1.22rem;margin-bottom:10px}.detour ol{padding-left:25px;margin:0}.detour li{margin:11px 0}.return-note{font-weight:650}.success{padding:18px 20px;border:1px solid rgba(88,213,173,.42);border-radius:15px;background:rgba(88,213,173,.1);color:#d7fff2}.help{padding:32px;margin-top:25px}.help details{border-top:1px solid var(--line)}.help details:last-child{border-bottom:1px solid var(--line)}.help summary{cursor:pointer;font-weight:750;padding:18px 5px}.help details p{padding:0 5px 17px;margin:0}footer{text-align:center;margin-top:28px;font-size:.9rem}.invalid{margin-top:15vh}@media(max-width:620px){:root{font-size:19px}.shell{padding:20px 14px 52px}.brandbar{align-items:stretch;flex-direction:column}.text-size{width:100%}.hero{padding:28px 22px}.steps>li{grid-template-columns:1fr;padding:25px 21px}.number{width:48px;height:48px}.button{width:100%;text-align:center}.detour{padding:19px 17px}.help{padding:26px 21px}}@media(prefers-reduced-motion:no-preference){.button,.text-size{transition:transform .15s,border-color .15s}}"""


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
