import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useDialogFocus } from "../useDialogFocus";

function Fixture({ onClose }: { onClose: () => void }) {
  const ref = useDialogFocus(onClose);
  return <div role="dialog" ref={ref} tabIndex={-1}><button>First</button><button disabled>Disabled</button><button>Last</button></div>;
}

describe("dialog keyboard lifecycle", () => {
  it("sets focus, wraps Tab, closes with Escape and restores trigger focus", () => {
    const trigger = document.createElement("button"); document.body.append(trigger); trigger.focus();
    const close = vi.fn(); const view = render(<Fixture onClose={close} />);
    const first = screen.getByText("First"); const last = screen.getByText("Last");
    expect(first).toHaveFocus();
    fireEvent.keyDown(first, { key: "Tab", shiftKey: true }); expect(last).toHaveFocus();
    fireEvent.keyDown(last, { key: "Tab" }); expect(first).toHaveFocus();
    fireEvent.keyDown(first, { key: "Escape" }); expect(close).toHaveBeenCalledOnce();
    view.unmount(); expect(trigger).toHaveFocus(); trigger.remove();
  });
});
