import { useEffect, useState } from "react";
import { api } from "../api";
import type { SetupStatus } from "../types";
import { SunIcon } from "./Icons";

interface Props {
  open: boolean;
  onClose: () => void;
  onConnected: () => void;
}

type Certificate = Awaited<ReturnType<typeof api.inspectCertificate>>;
type DiscoveredPvs = Awaited<ReturnType<typeof api.discoverPvs>>["candidates"][number];
type AutomaticCredentialState = "idle" | "trying" | "manual" | "success";

export function SetupDialog({ open, onClose, onConnected }: Props) {
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [step, setStep] = useState(1);
  const [host, setHost] = useState("192.168.1.100");
  const [credential, setCredential] = useState("");
  const [certificate, setCertificate] = useState<Certificate | null>(null);
  const [serverName, setServerName] = useState("Home solar");
  const [discovered, setDiscovered] = useState<DiscoveredPvs[]>([]);
  const [automaticCredentialState, setAutomaticCredentialState] = useState<AutomaticCredentialState>("idle");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    api.setupStatus().then((value) => {
      setStatus(value);
      setHost(value.host);
      setServerName(value.server_name);
      if (value.mode === "live" || value.node_mode === "client") setStep(5);
    }).catch((error: Error) => setMessage(error.message));
  }, [open]);

  if (!open) return null;

  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try {
      await action();
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Setup failed");
    } finally {
      setBusy(false);
    }
  }

  async function discover() {
    await perform(async () => {
      const result = await api.discoverPvs();
      setDiscovered(result.candidates);
      if (result.candidates.length === 1) setHost(result.candidates[0].host);
      setMessage(
        result.candidates.length
          ? `${result.candidates.length} compatible PVS gateway${result.candidates.length === 1 ? "" : "s"} found.`
          : "No compatible PVS gateway was found automatically. You can enter its local address below.",
      );
    });
  }

  async function chooseHost() {
    await perform(async () => {
      await api.configureHost(serverName);
      setStep(2);
      const result = await api.discoverPvs();
      setDiscovered(result.candidates);
      if (result.candidates.length === 1) setHost(result.candidates[0].host);
      setMessage(
        result.candidates.length
          ? `${result.candidates.length} compatible PVS gateway${result.candidates.length === 1 ? "" : "s"} found.`
          : "No compatible PVS gateway was found automatically. You can enter its local address below.",
      );
    });
  }

  async function verifyHost() {
    await perform(async () => {
      await api.setHost(host);
      const result = await api.probe();
      setMessage(`PVS found in ${Math.round(result.latency_ms)} ms.`);
      setStep(3);
    });
  }

  async function inspect() {
    await perform(async () => {
      setCertificate(await api.inspectCertificate());
    });
  }

  async function trust() {
    if (!certificate) return;
    await perform(async () => {
      await api.trustCertificate(certificate.fingerprint);
      setStep(4);
      setAutomaticCredentialState("trying");
      try {
        const result = await api.saveAutomaticCredential();
        setMessage(result.message);
        if (!result.stored) {
          setAutomaticCredentialState("manual");
          return;
        }
        setAutomaticCredentialState("success");
        await api.setMode("live");
        setStep(5);
        onConnected();
      } catch (error) {
        setAutomaticCredentialState("manual");
        throw error;
      }
    });
  }

  async function connect() {
    await perform(async () => {
      const normalized = credential.trim().toUpperCase();
      await api.saveCredential(normalized);
      await api.setMode("live");
      setAutomaticCredentialState("success");
      setStep(5);
      onConnected();
    });
  }

  async function retryAutomaticCredential() {
    await perform(async () => {
      setAutomaticCredentialState("trying");
      const result = await api.saveAutomaticCredential();
      setMessage(result.message);
      if (!result.stored) {
        setAutomaticCredentialState("manual");
        return;
      }
      setAutomaticCredentialState("success");
      await api.setMode("live");
      setStep(5);
      onConnected();
    });
  }

  return (
    <div className="dialog-backdrop" role="presentation">
      <section
        className={`setup-dialog ${step === 4 && automaticCredentialState === "manual" ? "credential-recovery" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="setup-title"
      >
        <button className="dialog-close" onClick={onClose} aria-label="Close setup">×</button>
        <div className="setup-brand"><span><SunIcon /></span> HelioSlate</div>
        <div className="setup-progress" aria-label={`Setup step ${step}`}>
          {[1, 2, 3, 4, 5].map((number) => <i key={number} className={number <= step ? "active" : ""} />)}
        </div>

        {step === 1 && (
          <div className="setup-content">
            <p className="eyebrow">Welcome</p>
            <h2 id="setup-title">Set up your household host</h2>
            <p>This computer will collect and store your solar history. Family members use the private browser link from Household Access—no second HelioSlate installation is needed.</p>
            <label className="field-label">
              Solar system name
              <input value={serverName} maxLength={80} onChange={(event) => setServerName(event.target.value)} />
            </label>
            <button className="primary-button" disabled={busy || !serverName.trim()} onClick={chooseHost}>
              {busy ? "Scanning your network…" : "Set up this host"}
            </button>
          </div>
        )}

        {step === 2 && (
          <div className="setup-content">
            <p className="eyebrow">Step 2</p>
            <h2 id="setup-title">Find your solar gateway</h2>
            <p>HelioSlate scans only your private local network and checks a public firmware endpoint. It does not send a credential during discovery.</p>
            {!!discovered.length && (
              <div className="discovery-results" aria-label="Discovered gateways">
                {discovered.map((candidate) => (
                  <button
                    key={candidate.host}
                    type="button"
                    className={candidate.host === host ? "selected" : ""}
                    onClick={() => setHost(candidate.host)}
                  >
                    <strong>{candidate.host}</strong>
                    <small>PVS firmware {candidate.firmware || "detected"}</small>
                  </button>
                ))}
              </div>
            )}
            <label className="field-label">
              Gateway address
              <input value={host} onChange={(event) => setHost(event.target.value)} inputMode="decimal" />
            </label>
            <div className="setup-actions">
              <button className="secondary-button" disabled={busy} onClick={discover}>{busy ? "Scanning…" : "Scan again"}</button>
              <button className="primary-button" disabled={busy || !host.trim()} onClick={verifyHost}>{busy ? "Checking…" : "Verify gateway"}</button>
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="setup-content">
            <p className="eyebrow">Step 3</p>
            <h2 id="setup-title">Trust the local certificate</h2>
            <p>The gateway uses its own HTTPS certificate. Review and approve its SHA-256 fingerprint before HelioSlate sends a credential.</p>
            {!certificate ? (
              <button className="primary-button" disabled={busy} onClick={inspect}>{busy ? "Reading…" : "Inspect certificate"}</button>
            ) : (
              <>
                <div className="fingerprint">
                  <span>SHA-256 fingerprint</span>
                  <code>{certificate.fingerprint}</code>
                  <small>Valid through {new Date(certificate.not_after).toLocaleDateString()}</small>
                </div>
                <button className="primary-button" disabled={busy} onClick={trust}>Trust this certificate</button>
              </>
            )}
          </div>
        )}

        {step === 4 && (
          <div className="setup-content">
            <p className="eyebrow">Step 4</p>
            <h2 id="setup-title">
              {automaticCredentialState === "trying" ? "Authenticating automatically" : "Finish local authentication"}
            </h2>

            {automaticCredentialState === "trying" && (
              <div className="automatic-credential-state" role="status">
                <span className="setup-spinner" aria-hidden="true" />
                <strong>Reading the gateway identity securely…</strong>
                <p>HelioSlate is retrieving only the serial information needed to authenticate through the certificate you approved. Nothing is sent outside your home network.</p>
              </div>
            )}

            {(automaticCredentialState === "manual" || automaticCredentialState === "idle") && (
              <>
                <p>Automatic identification was unavailable on this gateway or network. Enter the final five <strong>characters</strong> of the PVS gateway serial, including any letter.</p>
                <p className="credential-note">This is not a panel serial, Site ID, IP address, Wi-Fi password, or certificate fingerprint. HelioSlate verifies it before storing it in Windows Credential Manager.</p>

                <div className="credential-help">
                  <details open>
                    <summary>Find it in your router</summary>
                    <ol>
                      <li>Press <strong>Windows + R</strong>, enter <code>cmd</code>, and press Enter.</li>
                      <li>Enter <code>ipconfig</code>. Under the active Wi-Fi or Ethernet adapter, find <strong>Default Gateway</strong>.</li>
                      <li>Open that address in your browser, such as <code>https://192.168.1.1</code>. If HTTPS does not open, try HTTP.</li>
                      <li>Sign in to the router, then open <strong>Connected Devices</strong>, <strong>Device List</strong>, <strong>Network Map</strong>, <strong>Clients</strong>, <strong>DHCP Clients</strong>, or <strong>Attached Devices</strong>.</li>
                      <li>Look for a name containing <code>pvs6</code>, <code>pvs5</code>, <code>pvs</code>, <code>SunPower</code>, or <code>SunStrong</code>.</li>
                      <li>If it resembles <code>pvs6-ZT123456789012A4321</code>, enter the final five characters: <code>A4321</code>.</li>
                    </ol>
                    <p>Do not enter your router administrator password into HelioSlate.</p>
                  </details>
                  <details>
                    <summary>Check your monitoring app or paperwork</summary>
                    <p>In the SunPower or SunStrong app, look for <strong>Profile → System Information → PVS Serial Number</strong>. Installation or commissioning paperwork may also list the PVS gateway serial. Enter its final five characters.</p>
                  </details>
                  <details>
                    <summary>Check the gateway label safely</summary>
                    <p>Locate the SunPower PVS monitoring box, usually in the garage or outside near the solar electrical equipment. Check for an externally visible label marked <strong>S/N</strong> or <strong>Serial Number</strong>. Do not open electrical compartments or remove secured covers.</p>
                  </details>
                </div>

                <label className="field-label">
                  Last five characters of PVS gateway serial
                  <input
                    type="password"
                    value={credential}
                    maxLength={5}
                    autoCapitalize="characters"
                    spellCheck={false}
                    autoComplete="off"
                    placeholder="Example: A4321"
                    onChange={(event) => setCredential(
                      event.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 5),
                    )}
                  />
                </label>
                <div className="setup-actions">
                  <button className="secondary-button" disabled={busy} onClick={retryAutomaticCredential}>
                    {busy ? "Trying…" : "Try automatic again"}
                  </button>
                  <button className="primary-button" disabled={busy || credential.length !== 5} onClick={connect}>
                    {busy ? "Verifying…" : "Verify and connect"}
                  </button>
                </div>
              </>
            )}
          </div>
        )}

        {step === 5 && (
          <div className="setup-content setup-success">
            <span className="success-mark">✓</span>
            <p className="eyebrow">Ready</p>
            <h2 id="setup-title">HelioSlate is connected</h2>
            <p>Collection continues in the background. Invite read-only family viewers from Household Access.</p>
            <button className="primary-button" onClick={onClose}>Open dashboard</button>
          </div>
        )}

        {message && <p className={`setup-message ${
          ["found", "detected", "identified", "authenticated"].some((word) => message.toLowerCase().includes(word))
            ? "success"
            : ""
        }`}>{message}</p>}
        {status?.mode === "live" && status.node_mode === "host" && step < 5 && <p className="setup-message success">A live host connection is already configured.</p>}
      </section>
    </div>
  );
}
