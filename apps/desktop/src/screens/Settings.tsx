import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, downloadFile, get, post, request } from "../api/client";
import { importDataArchive, selectDataImport } from "../api/native";
import { describeError } from "../components/format";
import { useUiStore } from "../stores/ui";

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

export function Settings() {
  const queryClient = useQueryClient();
  const pushToast = useUiStore((s) => s.pushToast);
  const [keyInput, setKeyInput] = useState("");

  const { data: ai, error } = useQuery({
    queryKey: ["settings", "ai"],
    queryFn: () => get<AiSettings>("/settings/ai"),
  });

  const saveKey = useMutation({
    mutationFn: (api_key: string) =>
      request<void>("/settings/ai/key", { method: "PUT", body: JSON.stringify({ provider: ai?.provider, api_key }) }),
    onSuccess: () => {
      setKeyInput("");
      void queryClient.invalidateQueries({ queryKey: ["settings", "ai"] });
      pushToast("success", "API key stored in your OS keychain.");
    },
    onError: (e) => pushToast("error", describeError(e)),
  });

  const removeKey = useMutation({
    mutationFn: () => del("/settings/ai/key"),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["settings", "ai"] });
      pushToast("info", "API key removed from the keychain.");
    },
    onError: (e) => pushToast("error", describeError(e)),
  });

  const setMode = useMutation({
    mutationFn: (mode: AiSettings["mode"]) =>
      request<void>("/settings/ai/mode", { method: "PUT", body: JSON.stringify({ mode }) }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["settings", "ai"] });
      pushToast("success", "Diagnosis mode updated.");
    },
    onError: (e) => pushToast("error", describeError(e)),
  });

  const checkHealth = useMutation({
    mutationFn: () => request<ProviderHealth>("/settings/ai/health", { method: "POST" }),
    onError: (e) => pushToast("error", describeError(e)),
  });

  const fullExport = useMutation({
    mutationFn: () => post<{ filename: string; sha256: string }>("/data-exports"),
    onSuccess: async (result) => {
      await downloadFile(`/data-exports/${encodeURIComponent(result.filename)}/download?expected_sha256=${result.sha256}`, result.filename);
      pushToast("success", `Verified full-data export created. SHA-256: ${result.sha256.slice(0, 16)}…`);
    },
    onError: (e) => pushToast("error", describeError(e)),
  });

  const fullImport = useMutation({
    mutationFn: async () => {
      const archive = await selectDataImport();
      if (!archive) return null;
      const confirmation = window.prompt("Import replaces the current local projects after making a verified safety backup. Type IMPORT to continue.");
      if (confirmation !== "IMPORT") return null;
      return importDataArchive(archive, confirmation);
    },
    onSuccess: (message) => message && pushToast("success", message),
    onError: (e) => pushToast("error", describeError(e)),
  });

  const diagnostics = useMutation({
    mutationFn: () => post<{ filename: string; sha256: string; manifest: { redactions_applied: number } }>("/diagnostics"),
    onSuccess: async (result) => {
      await downloadFile(`/diagnostics/${encodeURIComponent(result.filename)}/download?expected_sha256=${result.sha256}`, result.filename);
      pushToast("success", `Diagnostics created with ${result.manifest.redactions_applied} secret redaction(s). Review the manifest before sharing.`);
    },
    onError: (e) => pushToast("error", describeError(e)),
  });

  const cloud = ai?.provider !== undefined && ai.provider !== "mock";
  const providerLabel = ai?.provider === "openai" ? "OpenAI" : ai?.provider === "gemini" ? "Gemini" : "Anthropic";
  const keyPlaceholder = ai?.provider === "anthropic" ? "sk-ant-…" : ai?.provider === "openai" ? "sk-…" : "AIza…";

  return (
    <main className="page">
      <div className="page-head">
        <h1>Settings</h1>
      </div>

      {error && (
        <div className="callout error" role="alert">
          {describeError(error)}
        </div>
      )}

      <section className="panel-section">
        <h3>AI diagnosis</h3>
        <p className="callout warning">Cloud providers and photo analysis are experimental and have not completed live-account verification. Health checks test connectivity, not diagnostic accuracy. Review every outbound request; photos cannot verify voltage or electrical continuity.</p>
        <fieldset className="form-grid" disabled={!ai || setMode.isPending}>
          <legend>Diagnosis mode</legend>
          <label className="check">
            <input
              type="radio"
              name="diagnosis-mode"
              checked={ai?.mode === "offline_demo"}
              onChange={() => setMode.mutate("offline_demo")}
            />
            <span><strong>Offline Demo Mode — simulated</strong><br /><span className="small dim">Deterministic mock diagnosis. No cloud transmission or API key.</span></span>
          </label>
          <label className="check">
            <input
              type="radio"
              name="diagnosis-mode"
              checked={ai?.mode === "anthropic_cloud"}
              onChange={() => setMode.mutate("anthropic_cloud")}
            />
            <span><strong>Anthropic Cloud Mode</strong><br /><span className="small dim">Shows the exact context and requires your approval before every transmission.</span></span>
          </label>
          <label className="check">
            <input
              type="radio"
              name="diagnosis-mode"
              checked={ai?.mode === "openai_cloud"}
              onChange={() => setMode.mutate("openai_cloud")}
            />
            <span><strong>OpenAI (ChatGPT) Cloud Mode</strong><br /><span className="small dim">Uses the OpenAI API with strict structured output after you approve the exact context.</span></span>
          </label>
          <label className="check">
            <input
              type="radio"
              name="diagnosis-mode"
              checked={ai?.mode === "gemini_cloud"}
              onChange={() => setMode.mutate("gemini_cloud")}
            />
            <span><strong>Google Gemini Cloud Mode</strong><br /><span className="small dim">Uses Gemini structured output after you approve the exact context.</span></span>
          </label>
        </fieldset>
        {ai && (
          <dl className="readout">
            <dt>Mode status</dt>
            <dd>{ai.health === "ready" ? "Ready" : "API key required"}</dd>
            <dt>Provider</dt>
            <dd className="mono">{ai.provider}</dd>
            <dt>Model</dt>
            <dd className="mono">{ai.model}</dd>
            <dt>API key</dt>
            <dd>
              {ai.api_key.configured
                ? `configured (${ai.api_key.source === "env" ? "environment variable" : "OS keychain"})`
                : ai.mode === "offline_demo" ? "not required in Offline Demo Mode" : "not configured"}
            </dd>
          </dl>
        )}
        {cloud && (
          <div className="section-gap">
            <button onClick={() => checkHealth.mutate()} disabled={checkHealth.isPending}>
              {checkHealth.isPending ? `Checking ${providerLabel}…` : "Check provider connection"}
            </button>
            {checkHealth.data && (
              <div className={`callout ${checkHealth.data.status === "ready" ? "info" : "error"}`} role="status">
                <strong>{checkHealth.data.status === "ready" ? "Provider ready" : "Provider unavailable"}</strong>
                <p className="small">{checkHealth.data.message}</p>
              </div>
            )}
          </div>
        )}

        {cloud && <div className="form-grid section-gap">
          <div className="field">
            <label htmlFor="set-key">{providerLabel} API key</label>
            <input
              id="set-key"
              type="password"
              value={keyInput}
              onChange={(e) => setKeyInput(e.target.value)}
              placeholder={keyPlaceholder}
              autoComplete="off"
              className="mono"
            />
            <p className="small dim">
              Stored only in your OS keychain and used only by the local backend. It never reaches the interface or
              leaves your machine except to call the selected provider API.
              {ai?.provider === "openai" && " A ChatGPT subscription does not include OpenAI API access or billing."}
            </p>
          </div>
          <div className="row">
            <button
              className="primary"
              onClick={() => saveKey.mutate(keyInput.trim())}
              disabled={saveKey.isPending || keyInput.trim().length < 8}
            >
              {saveKey.isPending ? "Saving…" : "Save key"}
            </button>
            {ai?.api_key.configured && ai.api_key.source !== "env" && (
              <button className="danger" onClick={() => removeKey.mutate()} disabled={removeKey.isPending}>
                Remove key
              </button>
            )}
          </div>
        </div>}
      </section>

      <section className="panel-section section-gap">
        <h3>Backup and recovery</h3>
        <p><Link to="/recovery">Open system recovery and database checks</Link></p>
        <p className="small dim">A full export includes the SQLite database and every project artifact with a versioned manifest and SHA-256 checksums. API keys, launch tokens, keychain data, logs, caches, and temporary files are excluded.</p>
        <div className="row">
          <button onClick={() => fullExport.mutate()} disabled={fullExport.isPending}>
            {fullExport.isPending ? "Verifying export…" : "Export all data"}
          </button>
          <button className="danger" onClick={() => fullImport.mutate()} disabled={fullImport.isPending || !window.__TAURI__}>
            {fullImport.isPending ? "Validating and importing…" : "Import full-data export…"}
          </button>
        </div>
        <p className="small dim">Import is available only in the packaged app. It runs while the backend is stopped, validates every checksum and database reference, creates a pre-import backup, activates staged data transactionally, and restarts the app.</p>
        <button onClick={() => diagnostics.mutate()} disabled={diagnostics.isPending}>
          {diagnostics.isPending ? "Redacting diagnostics…" : "Export diagnostics bundle"}
        </button>
        <p className="small dim">Diagnostics exclude project content and secrets. Review `manifest.json` before sharing.</p>
      </section>

      <section className="panel-section section-gap">
        <h3>Safety guarantees</h3>
        <ul>
          <li className="small">One reversible test at a time — a result must be recorded before the next test.</li>
          <li className="small">Mains-voltage and other dangerous work is always blocked, no matter what the AI suggests.</li>
          <li className="small">LastKnownGood never flashes firmware, edits code, or runs git commands that change anything.</li>
          <li className="small">Completed tests and checkpoints are immutable history.</li>
        </ul>
      </section>
    </main>
  );
}
