import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { ProjectState } from "@shared/api";
import { useSerialConnect, useSerialDisconnect, useSerialPorts, useSerialReconnect, useSerialSessions, useSerialStatus } from "../../api/hooks";
import { downloadFile } from "../../api/client";
import { useSerialStream } from "../../api/serialStream";
import { describeError, formatTime } from "../format";
import { useUiStore } from "../../stores/ui";

const BAUD_RATES = [9600, 19200, 38400, 57600, 74880, 115200, 230400, 460800, 921600];

function ErrorishLine({ content, filter }: { content: string; filter: string }) {
  const isError = /error|fail|panic|abort|watchdog|guru meditation/i.test(content);
  let body: ReactNode = content;
  if (filter) {
    const idx = content.toLowerCase().indexOf(filter.toLowerCase());
    if (idx >= 0) {
      body = (
        <>
          {content.slice(0, idx)}
          <mark>{content.slice(idx, idx + filter.length)}</mark>
          {content.slice(idx + filter.length)}
        </>
      );
    }
  }
  return <span className={isError ? "err" : undefined}>{body}</span>;
}

export function SerialMonitor({ state }: { state: ProjectState }) {
  const projectId = state.project.id;
  const { data: ports, isError: portsError, isPending: portsLoading } = useSerialPorts();
  const connect = useSerialConnect(projectId);
  const disconnect = useSerialDisconnect(projectId);
  const reconnect = useSerialReconnect(projectId);
  const { data: connectionState, isError: statusError, refetch: refreshStatus } = useSerialStatus(projectId);
  const { data: sessions } = useSerialSessions(projectId);
  const pushToast = useUiStore((s) => s.pushToast);

  const paused = useUiStore((s) => s.serialPaused);
  const setPaused = useUiStore((s) => s.setSerialPaused);
  const autoScroll = useUiStore((s) => s.serialAutoScroll);
  const setAutoScroll = useUiStore((s) => s.setSerialAutoScroll);
  const filter = useUiStore((s) => s.serialFilter);
  const setFilter = useUiStore((s) => s.setSerialFilter);

  const [port, setPort] = useState("");
  const [baud, setBaud] = useState(state.project.baud_rate ?? state.project.board_profile?.default_baud_rate ?? 115200);
  const [showTimestamps, setShowTimestamps] = useState(true);
  const [pendingAction, setPendingAction] = useState<"connect" | "disconnect" | "reconnect" | null>(null);
  const inFlight = useRef(false);
  const [actionError, setActionError] = useState("");
  const [refreshRequired, setRefreshRequired] = useState(false);
  const [exporting, setExporting] = useState(false);

  const { lines, setLines, transportState, serverDropped, historyStatus, droppedPausedLines } = useSerialStream(projectId, paused);
  const connected = connectionState?.state === "connected";
  const transitioning = connectionState?.state === "connecting" || connectionState?.state === "reconnecting";
  const activeSession = Boolean(connectionState?.active_session_id);
  const busy = Boolean(pendingAction) || connect.isPending || disconnect.isPending || reconnect.isPending;
  const statusReady = Boolean(connectionState) && !statusError && !refreshRequired;
  const locked = !statusReady || activeSession || connected || transitioning || busy;
  const displayedPort = activeSession || connected || transitioning ? connectionState?.selected_port ?? "" : port;
  const displayedBaud = activeSession || connected || transitioning ? connectionState?.baud_rate ?? baud : baud;
  const selected = ports?.find((item) => item.device === displayedPort);
  const canReconnect = statusReady && !busy && !transitioning && !activeSession && connectionState?.available_actions.includes("reconnect_now")
    && !["SERIAL_AMBIGUOUS_DEVICE", "SERIAL_IDENTITY_UNVERIFIED"].includes(connectionState?.last_error_code ?? "")
    && Boolean(connectionState?.device_identity?.serial_number);
  const canDisconnect = statusReady && !busy && (activeSession || connected || connectionState?.state === "reconnecting");
  const deviceLabel = pendingAction === "connect" ? "connecting" : pendingAction === "disconnect" ? "disconnecting" :
    pendingAction === "reconnect" ? "reconnect requested" : statusError || refreshRequired ? "status unconfirmed" :
    connectionState?.state.replaceAll("_", " ") ?? "checking status";
  const transportNote = transportState === "connected" ? "Live transport connected" : transportState === "unauthorized" ? "Live authentication expired; relaunch the app" : `Live transport ${transportState}`;
  const outputRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (autoScroll && outputRef.current) {
      outputRef.current.scrollTop = outputRef.current.scrollHeight;
    }
  }, [lines, autoScroll]);

  const latestSessionId = connectionState?.active_session_id ?? sessions?.[0]?.id;
  const latestSession = sessions?.find((session) => session.id === latestSessionId);
  const visibleLines = useMemo(
    () => lines.filter((line) => line.session_id === latestSessionId && (!filter || line.content.toLowerCase().includes(filter.toLowerCase()))),
    [lines, filter, latestSessionId],
  );

  async function runAction(action: "connect" | "disconnect" | "reconnect") {
    if (inFlight.current) return;
    if (action === "connect" && (locked || portsError || !selected)) return;
    if (action === "disconnect" && !canDisconnect) return;
    if (action === "reconnect" && !canReconnect) return;
    inFlight.current = true;
    setPendingAction(action);
    setActionError("");
    try {
      if (action === "connect") {
        await connect.mutateAsync({ port, baud_rate: baud });
        setPort("");
        pushToast("success", "Connected. Reading and saving serial output.");
      } else if (action === "disconnect") {
        await disconnect.mutateAsync();
        setPort("");
        pushToast("info", "Stopped reading. Saved session retained.");
      } else {
        await reconnect.mutateAsync();
        setPort("");
        pushToast("success", "Reconnect request completed.");
      }
    } catch (error) {
      setActionError(describeError(error));
      // A lost response can follow a successful request. Never silently retry.
      setRefreshRequired(true);
    } finally {
      const latest = await refreshStatus();
      if (latest.isError) setRefreshRequired(true);
      inFlight.current = false;
      setPendingAction(null);
    }
  }

  async function checkStatus() {
    const result = await refreshStatus();
    setRefreshRequired(result.isError);
    if (!result.isError) setActionError("");
  }

  const copyVisible = async () => {
    try {
      await navigator.clipboard.writeText(visibleLines.map((line) => `${line.timestamp} ${line.content}`).join("\n"));
      pushToast("success", `Copied ${visibleLines.length} serial lines.`);
    } catch {
      pushToast("error", "Clipboard unavailable. Select the output manually or export the saved session.");
    }
  };

  async function exportSession() {
    if (!latestSessionId || exporting) return;
    setExporting(true);
    try {
      await downloadFile(`/serial/sessions/${latestSessionId}/export`, `serial-session-${latestSessionId}.txt`);
      pushToast("success", "Exported retained serial session.");
    } catch (error) {
      pushToast("error", describeError(error));
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="serial-monitor">
      <p role="status" className="small">{transportNote} · device {deviceLabel}.</p>
      {serverDropped > 0 && <p role="status">Server subscriber queues have dropped {serverDropped} messages; the live transport reconciles history on reconnection.</p>}
      <div className="serial-toolbar">
        <span className={`serial-state serial-state-${connectionState?.state ?? "disconnected"}`} role="status">
          {deviceLabel}
          {connectionState?.state === "reconnecting" ? ` ${connectionState.reconnect_attempt}/${connectionState.reconnect_attempts_max}` : ""}
        </span>
        <select aria-label="Serial port" value={displayedPort} onChange={(e) => setPort(e.target.value)} disabled={locked || portsError}>
          <option value="">{portsLoading ? "Finding ports…" : portsError ? "Port discovery unavailable" : ports?.length ? "Select a port…" : "No ports found"}</option>
          {displayedPort && !selected && <option value={displayedPort}>{displayedPort} (not currently listed)</option>}
          {ports?.map((p) => (
            <option key={p.device} value={p.device}>
              {p.device}
              {p.product ? ` — ${p.product}` : ""}
              {p.is_fake ? " (simulated)" : " (physical)"}
            </option>
          ))}
        </select>
        <select aria-label="Baud rate" value={displayedBaud} onChange={(e) => setBaud(Number(e.target.value))} disabled={locked}>
          {!BAUD_RATES.includes(displayedBaud) && <option value={displayedBaud}>{displayedBaud}</option>}
          {BAUD_RATES.map((rate) => (
            <option key={rate} value={rate}>{rate}</option>
          ))}
        </select>
        {connected || activeSession || connectionState?.state === "reconnecting" ? (
          <button className="danger" onClick={() => void runAction("disconnect")} disabled={!canDisconnect}>
            {pendingAction === "disconnect" ? "Stopping…" : "Disconnect"}
          </button>
        ) : (
          <button className="primary" onClick={() => void runAction("connect")} disabled={locked || portsError || !selected}>
            {pendingAction === "connect" ? "Connecting…" : "Connect"}
          </button>
        )}
        {canReconnect && <button onClick={() => void runAction("reconnect")}>Reconnect now</button>}
        {(statusError || refreshRequired) && <button onClick={() => void checkStatus()} disabled={busy}>Check connection status</button>}
      </div>
      <p className="small">{activeSession ? "Disconnect stops acquisition; saved log retained. Recovery requires a unique device identity." :
        displayedPort ? `${selected?.is_fake || displayedPort === "FAKE-ESP32" ? "Simulated" : "Physical"} · ${displayedPort} · ${displayedBaud} baud. Match firmware baud; opening some physical adapters may reset a board.` :
        "Choose a port explicitly; match firmware baud. Opening some physical adapters may reset a board."}</p>
      {actionError && <p role="alert" className="small">{actionError} Check connection status before retrying.</p>}
      <div className="serial-toolbar">
        <button onClick={() => setPaused(!paused)} aria-pressed={paused}>
          {paused ? "Resume display" : "Pause display"}
        </button>
        <label className="check small">
          <input type="checkbox" checked={autoScroll} onChange={(e) => setAutoScroll(e.target.checked)} />
          Auto-scroll
        </label>
        {!autoScroll && <button className="ghost" onClick={() => setAutoScroll(true)}>Follow live</button>}
        <label className="check small">
          <input type="checkbox" checked={showTimestamps} onChange={(e) => setShowTimestamps(e.target.checked)} />
          Timestamps
        </label>
        <input
          aria-label="Filter serial output"
          placeholder="Filter…"
          value={filter}
          onChange={(e) => setFilter(e.target.value)}
        />
        <button className="ghost" onClick={() => setLines([])}>
          Clear display
        </button>
        <button className="ghost" onClick={() => void copyVisible()} disabled={visibleLines.length === 0}>Copy</button>
        <button className="ghost" onClick={() => void exportSession()} disabled={!latestSessionId || exporting}>{exporting ? "Exporting…" : "Export session"}</button>
      </div>

      <p className="small dim">{paused ? "Display paused; acquisition and logging continue while connected." : "Display live (current/latest session)."} {filter ? `${visibleLines.length} matching display lines; filter does not delete logs.` : "Clear display does not delete saved logs."}
        {latestSessionId ? ` Export includes retained session #${latestSessionId}${latestSession ? ` (started ${formatTime(latestSession.started_at)})` : ""}, not just visible lines.` : ""}</p>
      {connectionState?.last_error && (
        <div className="callout error" role="alert">
          <strong>{connectionState.last_error_code}</strong> — {connectionState.last_error} {connectionState.recovery_action}
          {connectionState.selected_port && <div className="small">Last attempted: {connectionState.selected_port} @ {connectionState.baud_rate} baud.</div>}
          <div className="small">You may continue the active experiment without serial; its state is preserved.</div>
        </div>
      )}
      <details className="serial-diagnostics small dim">
        <summary>Acquired {connectionState?.acquired_lines ?? 0} lines · {connectionState?.persistence_failed_lines ?? 0} database write failures · transport details</summary>
        <p>WebSocket messages evicted across subscribers: {connectionState?.websocket_messages_dropped ?? 0}. Device/driver acquisition loss is unknown; display loss does not establish acquisition loss.</p>
        {historyStatus && <p>{historyStatus}</p>}
      </details>
      {droppedPausedLines > 0 && <div className="callout warning">The paused buffer stayed at 5,000 lines; {droppedPausedLines} oldest line(s) were discarded from the display. The persisted session remains available.</div>}

      <div className="serial-output" ref={outputRef} aria-label="Serial output" tabIndex={0}
        onScroll={(event) => {
          const output = event.currentTarget;
          if (autoScroll && output.scrollHeight - output.scrollTop - output.clientHeight > 32) setAutoScroll(false);
        }}>
        {visibleLines.length === 0 && (
          <p className="dim small">
            {connected
              ? paused
                ? "Paused — incoming lines are buffered."
                : "Waiting for output… Verify the selected port and firmware baud if this remains empty."
              : "Select a port and Connect to read output. The app saves received lines to the project."}
          </p>
        )}
        {visibleLines.map((line, i) => (
          <div key={i} className="serial-line">
            {showTimestamps && <time>{line.timestamp.slice(11, 19)}</time>} <ErrorishLine content={line.content} filter={filter} />
          </div>
        ))}
      </div>
    </div>
  );
}
