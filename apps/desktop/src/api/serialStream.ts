/** WebSocket serial stream hook: buffers lines, supports pause without loss. */
import { useEffect, useRef, useState } from "react";
import type { SerialWsMessage } from "@shared/api";
import { websocketProtocols, wsUrl } from "./client";

export interface SerialLine { timestamp: string; content: string }
const MAX_LINES = 5000;
const MAX_PAUSED_LINES = 5000;

export function useSerialStream(projectId: number, paused: boolean) {
  const [lines, setLines] = useState<SerialLine[]>([]);
  const [connected, setConnected] = useState(false);
  const [lastEvent, setLastEvent] = useState<SerialWsMessage | null>(null);
  const buffer = useRef<SerialLine[]>([]);
  const [droppedPausedLines, setDroppedPausedLines] = useState(0);
  const pausedRef = useRef(paused);
  pausedRef.current = paused;

  useEffect(() => {
    if (!paused && buffer.current.length > 0) {
      const pending = buffer.current;
      buffer.current = [];
      setLines((previous) => [...previous, ...pending].slice(-MAX_LINES));
    }
  }, [paused]);

  useEffect(() => {
    let socket: WebSocket | null = null;
    let retry: ReturnType<typeof setTimeout>;
    let closed = false;

    const open = () => {
      socket = new WebSocket(wsUrl(`/ws/projects/${projectId}/serial`), websocketProtocols());
      socket.onmessage = (event) => {
        const message = JSON.parse(event.data as string) as SerialWsMessage;
        setLastEvent(message);
        if (message.type === "serial_status") setConnected(message.connected);
        if (message.type === "serial_line") {
          const line = { timestamp: message.timestamp, content: message.content };
          if (pausedRef.current) {
            buffer.current.push(line);
            if (buffer.current.length > MAX_PAUSED_LINES) {
              buffer.current = buffer.current.slice(-MAX_PAUSED_LINES);
              setDroppedPausedLines((count) => count + 1);
            }
          }
          else setLines((previous) => [...previous, line].slice(-MAX_LINES));
        }
      };
      socket.onclose = () => {
        if (!closed) retry = setTimeout(open, 1500);
      };
    };
    open();
    return () => {
      closed = true;
      clearTimeout(retry);
      socket?.close();
    };
  }, [projectId]);

  return { lines, setLines, connected, lastEvent, droppedPausedLines };
}
