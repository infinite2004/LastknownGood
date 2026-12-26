import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { ProjectState } from "@shared/api";
import { useSerialConnect, useSerialDisconnect, useSerialPorts, useSerialReconnect, useSerialSessions, useSerialStatus } from "../../api/hooks";
import { downloadFile } from "../../api/client";
import { useSerialStream } from "../../api/serialStream";
import { describeError } from "../format";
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
  const { data: ports } = useSerialPorts();
  const connect = useSerialConnect(projectId);
  const disconnect = useSerialDisconnect(projectId);
  const reconnect = useSerialReconnect(projectId);
  const { data: connectionState } = useSerialStatus(projectId);
  const { data: sessions } = useSerialSessions(projectId);
  const pushToast = useUiStore((s) => s.pushToast);

  const paused = useUiStore((s) => s.serialPaused);
  const setPaused = useUiStore((s) => s.setSerialPaused);
  const autoScroll = useUiStore((s) => s.serialAutoScroll);
  const setAutoScroll = useUiStore((s) => s.setSerialAutoScroll);
  const filter = useUiStore((s) => s.serialFilter);
  const setFilter = useUiStore((s) => s.setSerialFilter);

  const [port, setPort] = useState(state.project.active_serial_port ?? "");
  const [baud, setBaud] = useState(state.project.baud_rate ?? state.project.board_profile?.default_baud_rate ?? 115200);
  const [showTimestamps, setShowTimestamps] = useState(true);

  const { lines, setLines, transportState, serverDropped, historyStatus, droppedPausedLines } = useSerialStream(projectId, paused);
  const connected = connectionState?.state === "connected";
  const transportNote = transportState === "connected" ? "Live transport connected" : transportState === "unauthorized" ? "Live authentication expired; relaunch the app" : `Live transport ${transportState}`;
  const outputRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (autoScroll && outputRef.current) {
      outputRef.current.scrollTop = outputRef.current.scrollHeight;
    }
  }, [lines, autoScroll]);

  useEffect(() => {
    setPort(state.project.active_serial_port ?? "");
    setBaud(state.project.baud_rate ?? state.project.board_profile?.default_baud_rate ?? 115200);
  }, [projectId, state.project.active_serial_port, state.project.baud_rate, state.project.board_profile?.default_baud_rate]);

  const visibleLines = useMemo(
    () => (filter ? lines.filter((l) => l.content.toLowerCase().includes(filter.toLowerCase())) : lines),
    [lines, filter],
  );

  const doConnect = async () => {
    if (!port) return;
    try {
      await connect.mutateAsync({ port, baud_rate: baud });
      pushToast("success", `Connected to ${port} at ${baud} baud. Logging to the project.`);
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const doDisconnect = async () => {
    try {
      await disconnect.mutateAsync();
      pushToast("info", "Serial disconnected. The session log is saved.");
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const doReconnect = async () => {
    try {
      await reconnect.mutateAsync();
      pushToast("success", "Serial reconnect started.");
    } catch (error) {
      pushToast("error", describeError(error));
    }
  };

  const copyVisible = async () => {
    await navigator.clipboard.writeText(visibleLines.map((line) => `${line.timestamp} ${line.content}`).join("\n"));
    pushToast("success", `Copied ${visibleLines.length} serial lines.`);
  };

  const latestSessionId = connectionState?.active_session_id ?? sessions?.[0]?.id;

  return (
    <div className="serial-monitor">
      <p role="status" className="small">{transportNote} · device {connectionState?.state ?? "unknown"}. Device/driver acquisition loss is unknown.</p>
      {historyStatus && <p className="small">{historyStatus}</p>}
      {serverDropped > 0 && <p role="status">Server subscriber queues have dropped {serverDropped} messages; reconnect to reconcile persisted history.</p>}
      <div className="serial-toolbar">
        <span className={`serial-state serial-state-${connectionState?.state ?? "disconnected"}`} role="status">
          {(connectionState?.state ?? "disconnected").replaceAll("_", " ")}
          {connectionState?.state === "reconnecting" ? ` ${connectionState.reconnect_attempt}/${connectionState.reconnect_attempts_max}` : ""}
        </span>
        <select aria-label="Serial port" value={port} onChange={(e) => setPort(e.target.value)} disabled={connected}>
          {(!ports || ports.length === 0) && <option value="">No ports found</option>}
          {ports?.map((p) => (
            <option key={p.device} value={p.device}>
              {p.device}
              {p.product ? ` — ${p.product}` : ""}
              {p.is_fake ? " (simulated)" : ""}
            </option>
          ))}
        </select>
        <select aria-label="Baud rate" value={baud} onChange={(e) => setBaud(Number(e.target.value))} disabled={connected}>
          {BAUD_RATES.map((rate) => (
            <option key={rate} value={rate}>
              {rate}
            </option>
          ))}
        </select>
        {connected ? (
          <button className="danger" onClick={() => void doDisconnect()} disabled={disconnect.isPending}>
            Disconnect
          </button>
        ) : (
          <button className="primary" onClick={() => void doConnect()} disabled={connect.isPending || !port}>
            Connect
          </button>
        )}
        {connectionState && ["reconnecting", "device_removed", "permission_denied", "port_busy", "error"].includes(connectionState.state) && (
          <button onClick={() => void doReconnect()} disabled={reconnect.isPending}>Reconnect now</button>
        )}
        <button onClick={() => setPaused(!paused)} aria-pressed={paused}>
          {paused ? "Resume" : "Pause"}
        </button>
        <label className="check small">
          <input type="checkbox" checked={autoScroll} onChange={(e) => setAutoScroll(e.target.checked)} />
          Auto-scroll
        </label>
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
          Clear
        </button>
        <button className="ghost" onClick={() => void copyVisible()} disabled={visibleLines.length === 0}>Copy</button>
        <button className="ghost" onClick={() => latestSessionId && void downloadFile(`/serial/sessions/${latestSessionId}/export`, `serial-session-${latestSessionId}.txt`)} disabled={!latestSessionId}>Export session</button>
      </div>

      {connectionState?.last_error && (
        <div className="callout error" role="alert">
          <strong>{connectionState.last_error_code}</strong> — {connectionState.last_error} {connectionState.recovery_action}
          <div className="small">You may continue the active experiment without serial; its state is preserved.</div>
        </div>
      )}
      <p className="small dim" role="status">Acquired this app run: {connectionState?.acquired_lines ?? 0} lines · WebSocket messages evicted across subscribers: {connectionState?.websocket_messages_dropped ?? 0} · Database write failures: {connectionState?.persistence_failed_lines ?? 0} lines. Device/driver acquisition loss is unknown; display loss does not establish acquisition loss.</p>
      {droppedPausedLines > 0 && <div className="callout warning">The paused buffer stayed at 5,000 lines; {droppedPausedLines} oldest line(s) were discarded from the display. The persisted session remains available.</div>}

      <div className="serial-output" ref={outputRef} aria-label="Serial output" tabIndex={0}>
        {visibleLines.length === 0 && (
          <p className="dim small">
            {connected
              ? paused
                ? "Paused — incoming lines are buffered."
                : "Waiting for output… The ESP32 is restarted on connect; verify the selected port and baud rate if this remains empty."
              : "Connect to a port to stream output. Everything is logged to the project."}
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
