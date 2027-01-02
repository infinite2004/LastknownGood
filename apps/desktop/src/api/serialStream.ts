/** Bounded project-scoped serial transport, separate from physical device state. */
import { useEffect, useRef, useState } from "react";
import type { SerialEntry, SerialWsMessage } from "@shared/api";
import { ApiError, get, websocketProtocols, wsUrl } from "./client";

export interface SerialLine { timestamp: string; content: string; session_id?: number }
const MAX_LINES = 5000;
const BACKOFF = [1000, 2000, 5000, 10000];
const key = (line: SerialLine) => `${line.session_id ?? ""}:${line.timestamp.replace(/(?:Z|\+00:00)$/, "")}:${line.content}`;
export function mergeSerialLines(previous: SerialLine[], incoming: SerialLine[]) {
  const seen = new Set<string>();
  return [...previous, ...incoming].filter((line) => { const id = key(line); if (seen.has(id)) return false; seen.add(id); return true; })
    .sort((a, b) => a.timestamp.localeCompare(b.timestamp)).slice(-MAX_LINES);
}

export function useSerialStream(projectId: number, paused: boolean) {
  const [lines, setLines] = useState<SerialLine[]>([]);
  const [connected, setConnected] = useState(false);
  const [transportState, setTransportState] = useState<"connecting" | "connected" | "disconnected" | "unauthorized" | "unavailable">("connecting");
  const [lastEvent, setLastEvent] = useState<SerialWsMessage | null>(null);
  const [droppedPausedLines, setDroppedPausedLines] = useState(0);
  const [historyStatus, setHistoryStatus] = useState("");
  const [serverDropped, setServerDropped] = useState(0);
  const buffer = useRef<SerialLine[]>([]);
  const pausedRef = useRef(paused); pausedRef.current = paused;

  useEffect(() => {
    if (!paused && buffer.current.length) {
      const pending = buffer.current; buffer.current = [];
      setLines((old) => mergeSerialLines(old, pending));
    }
  }, [paused]);

  useEffect(() => {
    let socket: WebSocket | null = null;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let closed = false;
    let attempt = 0;
    let reconciling = false;
    buffer.current = []; setLines([]); setConnected(false); setLastEvent(null); setDroppedPausedLines(0); setServerDropped(0); setHistoryStatus("");
    const accept = (incoming: SerialLine[]) => {
      if (closed) return;
      if (pausedRef.current) {
        const pending = mergeSerialLines(buffer.current, incoming);
        const lost = Math.max(0, new Set([...buffer.current, ...incoming].map(key)).size - MAX_LINES);
        if (lost) setDroppedPausedLines((count) => count + lost);
        buffer.current = pending;
      } else setLines((old) => mergeSerialLines(old, incoming));
    };
    const reconcile = async () => {
      if (reconciling || closed) return;
      reconciling = true;
      try {
        const sessions = await get<{ id: number }[]>(`/projects/${projectId}/serial/sessions`);
        if (closed || !sessions[0]) return;
        let after = 0;
        const history: SerialLine[] = [];
        // Bounded to the latest session and 5,000 persisted entries; export retains the full log.
        for (let page = 0; page < 5; page++) {
          const rows = await get<SerialEntry[]>(`/serial/sessions/${sessions[0].id}?limit=1000&after_id=${after}`);
          if (closed) return;
          history.push(...rows);
          if (rows.length < 1000) break;
          after = rows[rows.length - 1].id;
        }
        accept(history);
        setHistoryStatus(history.length >= MAX_LINES ? "History view is limited to 5,000 lines; export the session for the complete retained log." : "Reconciled with the latest persisted session; unpersisted/device-level loss remains unknown.");
      } catch (error) {
        if (!closed) setHistoryStatus(error instanceof ApiError && error.status === 401 ? "History authentication expired; relaunch the app." : "History could not be reconciled. Retry or export the retained session.");
      } finally { reconciling = false; }
    };
    const open = () => {
      if (closed) return;
      setTransportState("connecting");
      const current = new WebSocket(wsUrl(`/ws/projects/${projectId}/serial`), websocketProtocols());
      socket = current;
      current.onopen = () => {
        if (closed || socket !== current) return;
        attempt = 0; setTransportState("connected"); void reconcile();
      };
      current.onmessage = (event) => {
        if (closed || socket !== current) return;
        try {
          const message = JSON.parse(event.data as string) as SerialWsMessage;
          setLastEvent(message);
          if ("websocket_messages_dropped" in message && typeof message.websocket_messages_dropped === "number") setServerDropped(message.websocket_messages_dropped);
          if (message.type === "serial_status") setConnected(message.connected);
          if (message.type === "serial_line" && typeof message.content === "string" && typeof message.timestamp === "string") accept([{ timestamp: message.timestamp, content: message.content, session_id: message.session_id }]);
        } catch { setHistoryStatus("An invalid transport message was ignored; retained history can be reconciled after reconnect."); }
      };
      current.onclose = (event) => {
        if (closed || socket !== current) return;
        setConnected(false); setTransportState("disconnected");
        if ([4401, 4403, 1008].includes(event.code)) { setTransportState("unauthorized"); return; }
        if (event.code === 4404) { setTransportState("unavailable"); return; }
        void (async () => {
          if (event.code === 1006) {
            try { await get(`/projects/${projectId}/serial/status`); }
            catch (error) {
              if (closed || socket !== current) return;
              if (error instanceof ApiError && [401, 403].includes(error.status)) { setTransportState("unauthorized"); return; }
              if (error instanceof ApiError && error.status === 404) { setTransportState("unavailable"); return; }
            }
          }
          if (!closed && socket === current) retry = setTimeout(open, BACKOFF[Math.min(attempt++, BACKOFF.length - 1)]);
        })();
      };
    };
    open();
    return () => {
      closed = true; clearTimeout(retry);
      if (socket) { socket.onopen = null; socket.onmessage = null; socket.onclose = null; socket.close(); }
    };
  }, [projectId]);
  return { lines, setLines, connected, transportState, lastEvent, droppedPausedLines, serverDropped, historyStatus };
}
