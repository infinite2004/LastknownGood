import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { ProjectState } from "@shared/api";
import { useSerialConnect, useSerialDisconnect, useSerialPorts } from "../../api/hooks";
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
  const pushToast = useUiStore((s) => s.pushToast);

  const paused = useUiStore((s) => s.serialPaused);
  const setPaused = useUiStore((s) => s.setSerialPaused);
  const autoScroll = useUiStore((s) => s.serialAutoScroll);
  const setAutoScroll = useUiStore((s) => s.setSerialAutoScroll);
  const filter = useUiStore((s) => s.serialFilter);
  const setFilter = useUiStore((s) => s.setSerialFilter);

  const [port, setPort] = useState(state.project.active_serial_port ?? "");
  const [baud, setBaud] = useState(state.project.baud_rate ?? state.project.board_profile?.default_baud_rate ?? 115200);

  const { lines, setLines, connected } = useSerialStream(projectId, paused);
  const outputRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (autoScroll && outputRef.current) {
      outputRef.current.scrollTop = outputRef.current.scrollHeight;
    }
  }, [lines, autoScroll]);

  useEffect(() => {
    if (!port && ports && ports.length > 0) setPort(ports[0].device);
  }, [ports, port]);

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

  return (
    <div>
      <div className="serial-toolbar">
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
        <button onClick={() => setPaused(!paused)} aria-pressed={paused}>
          {paused ? "Resume" : "Pause"}
        </button>
        <label className="check small">
          <input type="checkbox" checked={autoScroll} onChange={(e) => setAutoScroll(e.target.checked)} />
          Auto-scroll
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
      </div>

      <div className="serial-output" ref={outputRef} aria-label="Serial output" tabIndex={0}>
        {visibleLines.length === 0 && (
          <p className="dim small">
            {connected
              ? paused
                ? "Paused — incoming lines are buffered."
                : "Waiting for output…"
              : "Connect to a port to stream output. Everything is logged to the project."}
          </p>
        )}
        {visibleLines.map((line, i) => (
          <div key={i} className="serial-line">
            <time>{line.timestamp.slice(11, 19)}</time> <ErrorishLine content={line.content} filter={filter} />
          </div>
        ))}
      </div>
    </div>
  );
}
