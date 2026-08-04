import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { NewProject } from "../NewProject";

afterEach(() => vi.unstubAllGlobals());

describe("NewProject accessibility smoke", () => {
  it("exposes named form controls and keyboard-reachable actions", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } })));
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <NewProject />
        </MemoryRouter>
      </QueryClientProvider>,
    );
    expect(await screen.findByRole("heading", { name: "New project" })).toBeInTheDocument();
    const controls = [
      ...screen.getAllByRole("textbox"),
      ...screen.getAllByRole("combobox"),
      ...screen.getAllByRole("button"),
    ];
    for (const control of controls) {
      expect(control).toHaveAccessibleName();
    }
    const user = userEvent.setup();
    expect(document.activeElement).toBe(screen.getByLabelText("Name"));
    await user.tab();
    expect(document.activeElement).toBe(screen.getByLabelText("Board"));
  });
});
