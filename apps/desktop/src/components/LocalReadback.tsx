import { useEffect, useRef, useState } from "react";

/** A user-initiated, bounded readback of visible diagnostic text. Never select a remote voice. */
export function LocalReadback({ text }: { text: string }) {
  const active = useRef<SpeechSynthesisUtterance | null>(null);
  const nativeId = useRef<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const cancelNative = () => {
    if (timer.current !== null) { clearTimeout(timer.current); timer.current = null; }
    const id = nativeId.current;
    nativeId.current = null;
    if (id) void window.__TAURI__?.core.invoke("local_benchmark_readback", { action: "stop", id }).catch(() => undefined);
  };
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => () => {
    cancelNative();
    const utterance = active.current;
    active.current = null;
    if (utterance) {
      utterance.onend = null; utterance.onerror = null;
      window.speechSynthesis?.cancel();
    }
  }, [text]);
  const stop = () => {
    cancelNative();
    const utterance = active.current;
    active.current = null;
    if (utterance) { utterance.onend = null; utterance.onerror = null; window.speechSynthesis?.cancel(); }
    setSpeaking(false);
  };
  const read = () => {
    setError("");
    if (window.__TAURI__) {
      if (nativeId.current) return;
      const tauri = window.__TAURI__;
      const id = crypto.randomUUID();
      nativeId.current = id;
      setSpeaking(true);
      const fail = (failure: unknown) => {
        if (nativeId.current !== id) return;
        cancelNative(); setSpeaking(false);
        setError(typeof failure === "string" ? failure : "Local macOS playback did not complete.");
      };
      const poll = () => {
        if (nativeId.current !== id) return;
        void tauri.core.invoke<string>("local_benchmark_readback", { action: "status", id }).then(status => {
          if (nativeId.current !== id) return;
          if (status === "playing") timer.current = setTimeout(poll, 400);
          else { nativeId.current = null; setSpeaking(false); }
        }).catch(fail);
      };
      void tauri.core.invoke<string>("local_benchmark_readback", { action: "start", id, text }).then(() => {
        if (nativeId.current === id) poll();
        else void tauri.core.invoke("local_benchmark_readback", { action: "stop", id }).catch(() => undefined);
      }).catch(fail);
      return;
    }
    const engine = window.speechSynthesis;
    if (!engine || typeof SpeechSynthesisUtterance === "undefined") { setError("Local spoken readback is unavailable on this device."); return; }
    if (!text.trim() || text.length > 1500) { setError("Readback is unavailable for this result. Read the visible text instead."); return; }
    const voice = engine.getVoices().filter(v => v.localService && v.lang.toLowerCase().startsWith("en"))[0];
    if (!voice) { setError("No installed English local voice is available. No online voice will be used."); return; }
    if (engine.speaking || engine.pending) { setError("Another readback is active. Stop it before trying again."); return; }
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.voice = voice;
    active.current = utterance;
    setSpeaking(true);
    const finish = () => { if (active.current === utterance) { active.current = null; setSpeaking(false); } };
    utterance.onend = finish;
    utterance.onerror = () => { if (active.current === utterance) { finish(); setError("Local playback did not complete."); } };
    try { engine.speak(utterance); } catch { finish(); setError("Local playback did not start."); }
  };
  return <div className="section-gap">
    <div className="row"><button type="button" disabled={speaking} onClick={read}>Read next test aloud</button>{speaking&&<button type="button" onClick={stop}>Stop readback</button>}</div>
    <p className="small dim">Optional local English voice through the current system audio output. Not a direct glasses connection, voice command, or permission to perform a test.</p>
    {error&&<p role="alert" className="small">{error}</p>}
  </div>;
}
