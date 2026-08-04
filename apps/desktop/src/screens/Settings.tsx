import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { del, get, request } from "../api/client";
import { describeError } from "../components/format";
import { useUiStore } from "../stores/ui";

interface AiSettings {
  mode: "offline_demo" | "anthropic_cloud";
  provider: string;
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
      request<void>("/settings/ai/key", { method: "PUT", body: JSON.stringify({ api_key }) }),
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
        {ai?.mode === "anthropic_cloud" && (
          <div className="section-gap">
            <button onClick={() => checkHealth.mutate()} disabled={checkHealth.isPending}>
              {checkHealth.isPending ? "Checking Anthropic…" : "Check provider connection"}
            </button>
            {checkHealth.data && (
              <div className={`callout ${checkHealth.data.status === "ready" ? "info" : "error"}`} role="status">
                <strong>{checkHealth.data.status === "ready" ? "Provider ready" : "Provider unavailable"}</strong>
                <p className="small">{checkHealth.data.message}</p>
              </div>
            )}
          </div>
        )}

        <div className="form-grid section-gap">
          <div className="field">
            <label htmlFor="set-key">Anthropic API key</label>
            <input
              id="set-key"
              type="password"
              value={keyInput}
              onChange={(e) => setKeyInput(e.target.value)}
              placeholder="sk-ant-…"
              autoComplete="off"
              className="mono"
            />
            <p className="small dim">
              Stored only in your OS keychain and used only by the local backend. It never reaches the interface or
              leaves your machine except to call the Anthropic API.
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
        </div>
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
