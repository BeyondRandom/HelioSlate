import { useState, type FormEvent } from "react";
import { api } from "../api";
import { openMailDraft, type EmailDraft } from "../emailDraft";
import type { HouseholdAccess } from "../types";
import { isUpdateLink } from "../viewerUpdates";
import packageInfo from "../../package.json";
import { HouseholdIcon, InstallIcon } from "./Icons";
import "./viewerUpdates.css";

type Member = HouseholdAccess["members"][number];
type ViewerProps = {
  enabled: boolean;
  integrations: HouseholdAccess["integrations"];
  working: string;
  onRevoke: (id: string, name: string) => void;
  timeAgo: (date: string) => string;
};
type SenderProps = Pick<ViewerProps, "integrations"> & { onRefresh: () => Promise<unknown> };

export function ViewerUpdates({ members, onRefresh, ...props }: ViewerProps & SenderProps & { members: Member[] }) {
  return (
    <section className="access-section glass-card viewer-updates">
      <div className="card-heading">
        <div><p className="eyebrow">Approved accounts</p><h2>Household viewers</h2></div>
        <span className="subtle">{members.length} approved</span>
      </div>
      {members.length > 0 && <p className="viewer-guide">{props.enabled
        ? "Refresh access reloads open dashboards running v0.17 or later. For an older app, send a fresh link to open in Safari or Chrome. Approval stays in place."
        : "Enable private remote access to refresh dashboards and share links."}</p>}
      <div className="viewer-list">
        {members.map(member => <Viewer key={member.id} member={member} {...props} />)}
      </div>
      <SenderSettings integrations={props.integrations} onRefresh={onRefresh} />
    </section>
  );
}

function Viewer({ member, enabled, working, onRevoke, timeAgo, integrations }: ViewerProps & { member: Member }) {
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);
  const [manualLink, setManualLink] = useState("");
  const [draft, setDraft] = useState<(EmailDraft & { linkId: string }) | null>(null);
  const disabled = !!busy || working === member.id;
  const name = member.display_name || member.login || "viewer";

  async function run(action: "copy" | "draft" | "refresh" | "email") {
    setBusy(action);
    setMessage("");
    setFailed(false);
    setManualLink("");
    if (action !== "email") setDraft(null);
    try {
      if (action === "refresh" || action === "email") {
        await api.requestViewerUpdate(member.id, action, action === "email" ? draft?.linkId : undefined);
        setDraft(null);
        setMessage(action === "email"
          ? "Update link sent to " + member.login + "."
          : "Refresh requested. If the old screen stays open, send a fresh link.");
        return;
      }
      const link = await api.viewerUpdateLink(member.id);
      if (action === "draft" && link.draft) {
        setDraft({ ...link.draft, linkId: link.link_id });
      } else if (action === "draft") {
        setManualLink(link.url);
        setMessage("This account needs a manually shared link.");
      } else {
        try {
          await navigator.clipboard.writeText(link.url);
          setMessage("Fresh link copied. Share it privately with " + name + ".");
        } catch {
          setManualLink(link.url);
          setMessage("Select and copy this private link.");
        }
      }
    } catch (error) {
      setFailed(true);
      setMessage(error instanceof Error ? error.message : "Please try again.");
    } finally {
      setBusy("");
    }
  }

  return (
    <article className="viewer-row">
      <div className="viewer-main">
        <span className="device-avatar approved"><HouseholdIcon /></span>
        <div className="viewer-name"><strong>{name}</strong><small>{member.login}
          {member.last_seen_at && " · Last seen " + timeAgo(member.last_seen_at)}</small></div>
        <div className="viewer-controls">
          <button className="secondary-button" disabled={!enabled || disabled} onClick={() => run("refresh")}>
            {busy === "refresh" ? "Requesting…" : "Refresh access"}</button>
          <button className="secondary-button copy-viewer-link" disabled={!enabled || disabled} onClick={() => run("copy")}>
            {busy === "copy" ? "Copying…" : "Copy fresh link"}</button>
          <button className="secondary-button" aria-expanded={!!draft} disabled={!enabled || disabled}
            onClick={() => draft ? setDraft(null) : run("draft")}>{draft ? "Close email" : "Email link"}</button>
        </div>
        <button className="text-danger" disabled={disabled} onClick={() => onRevoke(member.id, name)}>Revoke</button>
      </div>
      {enabled && draft && (
        <div className="viewer-compose">
          <strong>{draft.subject}</strong>
          <small>To {draft.to}</small>
          <p>{draft.body}</p>
          <div className="viewer-mail-actions">
            {integrations?.email_configured && <button className="secondary-button copy-viewer-link" disabled={disabled}
              onClick={() => run("email")}>{busy === "email" ? "Sending…" : "Send now from " + integrations.smtp_sender}</button>}
            <button className="secondary-button" disabled={disabled} onClick={() => openMailDraft(draft, "default")}>Open mail app</button>
            <button className="secondary-button" disabled={disabled} onClick={() => openMailDraft(draft, "gmail")}>Gmail</button>
            <button className="secondary-button" disabled={disabled} onClick={() => openMailDraft(draft, "outlook")}>Outlook</button>
          </div>
          {!integrations?.email_configured && <small>Review and send in your mail app, or set up direct email below.</small>}
        </div>
      )}
      {message && <p className={failed ? "viewer-feedback error" : "viewer-feedback"} role="status">{message}</p>}
      {enabled && manualLink && <input aria-label="Private dashboard link" readOnly value={manualLink} onFocus={e => e.target.select()} />}
    </article>
  );
}

function SenderSettings({ integrations, onRefresh }: SenderProps) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const fields = new FormData(form);
    setBusy(true);
    setError("");
    try {
      if (integrations?.email_configured) {
        await api.removeEmailIntegration();
      } else {
        await api.configureEmail(String(fields.get("host")).trim(), Number(fields.get("port")),
          String(fields.get("sender")).trim(), String(fields.get("password")), true);
      }
      form.reset();
      await onRefresh();
    } catch {
      setError("Could not update the sender. Check your email settings and try again.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <details className="viewer-sender">
      <summary>{integrations?.email_configured ? "Direct email · " + integrations.smtp_sender : "Set up direct email (optional)"}</summary>
      <form onSubmit={save}>
        {integrations?.email_configured ? (
          <p>Use Email link and choose Send now to send an update from this address. Removing the sender clears the stored app password.</p>
        ) : (
          <>
            <p>Send update links from this PC. Use your provider’s SMTP settings and an app password. Windows Credential Manager stores the password. You can always use email drafts without setting this up.</p>
            <div className="viewer-fields">
              <label>Sender address<input name="sender" type="email" required autoComplete="off" /></label>
              <label>SMTP server<input name="host" placeholder="smtp.example.org" minLength={3} required autoComplete="off" /></label>
              <label>Port<input name="port" type="number" min={1} max={65535} defaultValue={587} required /></label>
              <label>App password<input name="password" type="password" minLength={4} required autoComplete="new-password" /></label>
            </div>
          </>
        )}
        <button className="secondary-button" disabled={busy}>{busy ? "Updating…" : integrations?.email_configured ? "Remove sender" : "Save sender"}</button>
        {error && <p role="alert" className="viewer-feedback error">{error}</p>}
      </form>
    </details>
  );
}

export function UpdateNotice({ installed, startInstall, current }: {
  installed: boolean; startInstall: () => void; current: boolean;
}) {
  const [visible, setVisible] = useState(() => isUpdateLink(window.location.pathname));
  if (!visible) return null;
  return (
    <section className="update-notice">
      <div>
        <strong>{current ? "You’re up to date" : "Dashboard open"} · HelioSlate v{packageInfo.version}</strong>
        <p>{installed ? "Your household access is active." : "Still seeing an old version from your Home Screen? Save this dashboard, then test the new icon before removing the old one."}</p>
      </div>
      {!installed && <button className="secondary-button" onClick={startInstall}><InstallIcon /> Install app</button>}
      <button className="dismiss-update" aria-label="Dismiss update notice" onClick={() => {
        window.history.replaceState(null, "", "/");
        setVisible(false);
      }}>×</button>
    </section>
  );
}
