import { useEffect, useRef } from "react";

/** Keep keyboard focus inside a modal and return it to its trigger on close. */
export function useDialogFocus(onClose: () => void) {
  const root = useRef<HTMLDivElement>(null);
  const close = useRef(onClose);
  close.current = onClose;
  useEffect(() => {
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const dialog = root.current;
    if (!dialog) return;
    const controls = () => Array.from(dialog.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), a[href], [tabindex="0"]'));
    const initial = dialog.querySelector<HTMLElement>("[data-dialog-initial-focus]");
    if (initial) initial.focus({ preventScroll: true });
    else (controls()[0] ?? dialog).focus();
    const handle = (event: KeyboardEvent) => {
      if (event.key === "Escape") { event.preventDefault(); close.current(); }
      if (event.key !== "Tab") return;
      const items = controls();
      const first = items[0]; const last = items[items.length - 1];
      if (!first) { event.preventDefault(); dialog.focus(); }
      else if (event.shiftKey && (document.activeElement === first || document.activeElement === dialog)) { event.preventDefault(); last?.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    };
    dialog.addEventListener("keydown", handle);
    return () => { dialog.removeEventListener("keydown", handle); if (previous?.isConnected) previous.focus(); };
  }, []);
  return root;
}
