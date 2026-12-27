import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { BACKEND_URL, del, downloadFile, get, post, request } from "../api/client";
import { importDataArchive, selectDataImport } from "../api/native";
import { describeError } from "../components/format";

interface AiSettings {
  mode: "offline_demo" | "anthropic_cloud" | "openai_cloud" | "gemini_cloud";
  provider: "mock" | "anthropic" | "openai" | "gemini";
  model: string;
  health: "ready" | "configuration_required";
  api_key: { configured: boolean; source: string | null };
}

interface ProviderHealth {
  status: "ready" | "unavailable";
  code: string;
  message: string;
  provider: string;
  model: string;
}

interface RuntimeIdentity {
  native_test_mode: boolean;
  build: { available: boolean; source_commit?: string; source_dirty?: boolean; backend_source_sha256?: string };
}

const modes: Array<[AiSettings["mode"], string, string]> = [
  ["offline_demo", "Offline Demo Mode — simulated", "Deterministic mock diagnosis. No cloud transmission or API key."],
  ["anthropic_cloud", "Anthropic Cloud Mode", "Requires review and approval of each outbound diagnosis."],
  ["openai_cloud", "OpenAI (ChatGPT) Cloud Mode", "Requires review and approval of each outbound diagnosis."],
  ["gemini_cloud", "Google Gemini Cloud Mode", "Requires review and approval of each outbound diagnosis."],
];

function ProviderSettings({ ai, refresh, fetching }: { ai: AiSettings; refresh: () => Promise<void>; fetching: boolean }) {
  const [keyInput, setKeyInput] = useState("");
  const [health, setHealth] = useState<ProviderHealth>();
  const [pending, setPending] = useState<string>();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [uncertain, setUncertain] = useState(false);
  const [confirmRemoval, setConfirmRemoval] = useState(false);
  const lock = useRef(false);
  const cloud = ai.provider !== "mock";
  const providerLabel = ai.provider === "openai" ? "OpenAI" : ai.provider === "gemini" ? "Gemini" : "Anthropic";
  const blocked = !!pending || fetching || uncertain;
  const run = async (label: string, action: () => Promise<void>, settingsChange = false) => {
    if (lock.current) return;
    lock.current = true;
    setPending(label); setError(""); setMessage(""); setHealth(undefined); setConfirmRemoval(false);
    try {
      await action();
      if (settingsChange) await refresh();
      setUncertain(false);
    } catch (e) {
      setError(describeError(e));
      if (settingsChange || label === "Checking provider connectivity…") setUncertain(true);
    } finally {
      lock.current = false;
      setPending(undefined);
    }
  };
  return (
    <section className="panel-section">
      <h3>AI diagnosis</h3>
      <p className="callout warning">Cloud providers and photo analysis are experimental and have not completed live-account verification. Changing mode does not send project context; prior approval candidates may become stale. Every outbound diagnosis needs separate approval.</p>
      <fieldset className="form-grid" disabled={blocked}>
        <legend>Saved diagnosis mode</legend>
        {modes.map(([mode, label, description]) => (
          <label className="check" key={mode}>
            <input type="radio" name="diagnosis-mode" checked={ai.mode === mode} onChange={() => {
              setKeyInput("");
              void run("Saving mode…", async () => {
                await request<void>("/settings/ai/mode", { method: "PUT", body: JSON.stringify({ mode }) });
                setMessage("Diagnosis mode saved. No project context sent.");
              }, true);
            }} />
            <span><strong>{label}</strong><br /><span className="small dim">{description}</span></span>
          </label>
        ))}
      </fieldset>
      <dl className="readout">
        <dt>Configuration</dt><dd>{!cloud ? "Simulated / local" : ai.health === "ready" ? "Key configured; connectivity unverified" : "API key required"}</dd>
        <dt>Provider</dt><dd className="mono">{ai.provider}</dd>
        <dt>Model</dt><dd className="mono">{ai.model}</dd>
        <dt>API key</dt><dd>{ai.api_key.configured ? `configured (${ai.api_key.source === "env" ? "environment variable" : "OS keychain"})` : cloud ? "not configured" : "not required in Offline Demo Mode"}</dd>
      </dl>
      {pending && <p role="status">{pending}</p>}
      {message && !pending && !error && <p role="status">{message}</p>}
      {error && <p className="callout error" role="alert">{error}</p>}
      {uncertain && <button disabled={!!pending || fetching} onClick={() => void run("Refreshing saved settings…", async () => {}, true)}>Refresh saved settings before retry</button>}
      {cloud && <>
        <div className="section-gap">
          <p className="small dim">An explicit connectivity check contacts {providerLabel} using the configured account and may incur API usage. It does not send project context or establish diagnostic accuracy or consent.</p>
          <button disabled={blocked} onClick={() => void run("Checking provider connectivity…", async () => {
            const result = await post<ProviderHealth>(`/settings/ai/health?expected_provider=${ai.provider}`);
            if (result.provider !== ai.provider || result.model !== ai.model) throw new Error("Provider changed. Refresh settings.");
            setHealth(result);
          })}>Check {providerLabel} connection</button>
          {health && health.provider === ai.provider && health.model === ai.model && <div className={`callout ${health.status === "ready" ? "info" : "error"}`} role="status">
            <strong>{providerLabel}: {health.status === "ready" ? "Connectivity check passed" : "Connectivity unavailable"}</strong>
            <p className="small">{health.message}</p><p className="small">Not a diagnosis or approval to transmit context.</p>
          </div>}
        </div>
        <div className="form-grid section-gap">
          <div className="field">
            <label htmlFor="set-key">{providerLabel} API key</label>
            <input id="set-key" type="password" value={keyInput} disabled={blocked} onChange={(e) => setKeyInput(e.target.value)} autoComplete="off" className="mono" />
            <p className="small dim">Entered here and sent to the local backend for OS keychain storage; the saved secret is never returned to this interface. Used only for the selected provider API. {ai.provider === "openai" && "A ChatGPT subscription does not include OpenAI API billing."}</p>
            {ai.api_key.source === "env" && <p className="small dim">Environment keys must be managed outside the app. A saved keychain entry takes precedence over an environment key.</p>}
          </div>
          <div className="row">
            <button className="primary" disabled={blocked || keyInput.trim().length < 8 || keyInput.trim().length > 4096} onClick={() => {
              const api_key = keyInput.trim();
              setKeyInput("");
              void run(`Saving ${providerLabel} key…`, async () => {
                await request<void>("/settings/ai/key", { method: "PUT", body: JSON.stringify({ provider: ai.provider, api_key }) });
                setMessage(`${providerLabel} key stored in the OS keychain.`);
              }, true);
            }}>Save {providerLabel} key</button>
            {ai.api_key.source === "keychain" && <button className="danger" disabled={blocked} onClick={() => setConfirmRemoval(true)}>Remove {providerLabel} key…</button>}
          </div>
          {confirmRemoval && <div className="callout warning">
            <p>Remove the saved {providerLabel} key from your OS keychain? An environment key may still be active. This does not revoke the key at the provider.</p>
            <div className="row"><button disabled={blocked} onClick={() => setConfirmRemoval(false)}>Keep key</button>
              <button className="danger" disabled={blocked} onClick={() => { setKeyInput(""); void run(`Removing ${providerLabel} key…`, async () => {
                await del(`/settings/ai/key/${ai.provider}`);
                setMessage(`${providerLabel} keychain entry removed. Review the saved configuration.`);
              }, true); }}>Confirm removal</button></div>
          </div>}
        </div>
      </>}
    </section>
  );
}

interface Archive { filename: string; sha256: string; manifest?: { redactions_applied?: number } }
type ArchiveKind = "data-exports" | "diagnostics";
function BackupSettings() {
  const [pending, setPending] = useState("");
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [archive, setArchive] = useState<{ kind: ArchiveKind; value: Archive; handedOff: boolean }>();
  const [importPath, setImportPath] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const lock = useRef(false);
  const run = async (label: string, action: () => Promise<void>) => {
    if (lock.current) return;
    lock.current = true; setPending(label); setError(""); setStatus("");
    try { await action(); } catch (e) { setError(describeError(e)); }
    finally { lock.current = false; setPending(""); }
  };
  const download = async (kind: ArchiveKind, value: Archive) => {
    setPending("Verifying checksum and downloading…");
    await downloadFile(`/${kind}/${encodeURIComponent(value.filename)}/download?expected_sha256=${value.sha256}`, value.filename);
    setArchive({ kind, value, handedOff: true });
    setStatus("Verified archive handed to the download system. Check the saved file in your downloads.");
  };
  const generate = (kind: ArchiveKind) => void run("Preparing local archive…", async () => {
    setArchive(undefined);
    const value = await post<Archive>(`/${kind}`);
    setArchive({ kind, value, handedOff: false });
    await download(kind, value);
  });
  const disabled = !!pending || !!importPath;
  return <section className="panel-section section-gap">
    <h3>Backup and recovery</h3>
    <p><Link to="/recovery">Open system recovery and database checks</Link></p>
    <p className="small dim">A full export includes the SQLite database and project artifacts with a versioned manifest and SHA-256 checksums. API keys, launch tokens, keychain data, logs, caches and temporary files are excluded. The archive contains private project data; it is never sent automatically.</p>
    <div className="row">
      <button disabled={disabled} onClick={() => generate("data-exports")}>Export all data</button>
      <button className="danger" disabled={disabled || !window.__TAURI__} onClick={() => void run("Selecting local archive…", async () => {
        const selected = await selectDataImport();
        if (selected) { setImportPath(selected); setConfirmation(""); }
        else setStatus("Import canceled. No data changed.");
      })}>Import full-data export…</button>
    </div>
    <p className="small dim">Import is available only in the packaged app. It stops the backend, validates checksums and database references, creates a safety backup, replaces local data transactionally and restarts the app.</p>
    {importPath && <div className="callout warning">
      <strong>Review local data replacement</strong>
      <p className="mono">{importPath.split(/[\\/]/).pop()}</p>
      <p>All current local projects will be replaced after validation and a safety backup. Type IMPORT to confirm and restart.</p>
      <label>Confirmation <input value={confirmation} disabled={!!pending} onChange={(e) => setConfirmation(e.target.value)} autoComplete="off" /></label>
      <div className="row"><button disabled={!!pending} onClick={() => { setImportPath(""); setConfirmation(""); setStatus("Import canceled. No data changed."); }}>Cancel import</button>
        <button className="danger" disabled={!!pending || confirmation !== "IMPORT"} onClick={() => void run("Validating and importing…", async () => {
          const selected = importPath; setImportPath(""); setConfirmation("");
          setStatus(await importDataArchive(selected, "IMPORT"));
        })}>Replace local data and restart</button></div>
    </div>}
    <button disabled={disabled} onClick={() => generate("diagnostics")}>Export diagnostics bundle</button>
    <p className="small dim">Diagnostics contain runtime metadata and a redacted backend log tail, not project database contents or artifacts. Review all files and manifest.json before sharing; nothing is sent to support automatically.</p>
    {pending && <p role="status">{pending}</p>}
    {error && <p className="callout error" role="alert">{error}</p>}
    {status && <p role="status">{status}</p>}
    {archive && <div className="callout info">
      <strong>{archive.kind === "diagnostics" ? "Diagnostics" : "Full-data backup"} created locally</strong>
      <p className="mono">{archive.value.filename}</p>
      <p className="small mono" style={{ overflowWrap: "anywhere" }}>SHA-256: {archive.value.sha256}</p>
      {archive.kind === "diagnostics" && <p className="small">Secret redactions: {archive.value.manifest?.redactions_applied ?? "See manifest"}.</p>}
      <button disabled={disabled} onClick={() => void run("Verifying saved archive…", () => download(archive.kind, archive.value))}>{archive.handedOff ? "Download same archive again" : "Retry download of same archive"}</button>
    </div>}
  </section>;
}

export function Settings() {
  const ai = useQuery({ queryKey: ["settings", "ai"], queryFn: () => get<AiSettings>("/settings/ai") });
  const identity = useQuery({ queryKey: ["settings", "runtime-identity"], queryFn: () => get<RuntimeIdentity>("/settings/runtime-identity") });
  return <main className="page">
    <div className="page-head"><h1>Settings</h1></div>
    <section className="panel-section">
      <h3>Local trust</h3>
      <p className="small dim">Project data stays in the local runtime unless you explicitly approve an outbound diagnosis or share an export. Runtime identity is reported by the connected backend, not an independent security attestation.</p>
      <dl className="readout">
        <dt>Backend address</dt><dd className="mono">{BACKEND_URL}</dd>
        <dt>Runtime</dt><dd>{identity.isError ? "Unavailable" : identity.data ? identity.data.native_test_mode ? "Isolated native test runtime" : "Connected" : "Checking…"}</dd>
        <dt>Build provenance</dt><dd>{identity.data?.build.available ? identity.data.build.source_dirty ? "Modified source build" : "Stamped source build" : "No packaged build stamp available"}</dd>
        {identity.data?.build.source_commit && <><dt>Source revision</dt><dd className="mono" style={{ overflowWrap: "anywhere" }}>{identity.data.build.source_commit}</dd></>}
      </dl>
      <button disabled={identity.isFetching} onClick={() => void identity.refetch()}>Refresh runtime identity</button>
    </section>
    {ai.error && <div className="callout error"><p role="alert">{describeError(ai.error)}</p><button disabled={ai.isFetching} onClick={() => void ai.refetch()}>Refresh saved settings</button></div>}
    {ai.data && !ai.isError && <ProviderSettings key={`${ai.data.provider}:${ai.data.model}`} ai={ai.data} fetching={ai.isFetching} refresh={async () => { await ai.refetch({ throwOnError: true }); }} />}
    <BackupSettings />
    <section className="panel-section section-gap"><h3>Safety boundaries</h3>
      <ul><li className="small">One manual observation at a time; record the outcome before another.</li>
        <li className="small">No firmware flashing, code edits or destructive git commands by the application.</li>
        <li className="small">Snapshots record context, not proof of physical measurements or automatic rollback.</li></ul>
      <Link to="/help">Read workflow and safety guidance</Link>
    </section>
  </main>;
}
