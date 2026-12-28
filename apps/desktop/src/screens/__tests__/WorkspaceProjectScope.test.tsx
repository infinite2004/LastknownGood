import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter, useNavigate } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ArduinoInboxEntryOut } from "@shared/generated/models";
import type { Project, ProjectState } from "@shared/api";
import App from "../../App";
import { useUiStore } from "../../stores/ui";
import { readBenchPreference, writeBenchPreference } from "../../stores/benchPreference";

class FakeSocket {
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: string }) => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;
  close = vi.fn();
  constructor(public url: string) {}
}

function makeProject(id: number, name: string, status: Project["status"]): Project {
  return {
    id,
    name,
    description: `${name} description`,
    status,
    workflow_state: status === "working" ? "working" : "observing",
    board_profile_id: null,
    board_profile: null,
    firmware_path: null,
    git_repository_path: null,
    active_serial_port: null,
    baud_rate: null,
    power_source: "USB 5V",
    created_at: "2026-01-01T00:00:00",
    updated_at: "2026-01-01T00:00:00",
  };
}

function makeState(project: Project): ProjectState {
  return {
    project,
    components: [],
    pins: [],
    evidence_count: 0,
    latest_symptom: null,
    active_experiment: null,
    latest_diagnosis: null,
    last_checkpoint: null,
    git: null,
    serial_connected: false,
    allowed_workflow_events: [],
  };
}

function installBackend(buildEvidence: unknown[] = [], linked = false, inbox: ArduinoInboxEntryOut[] = []) {
  const project1 = makeProject(1, "Alpha Bench", "working");
  if (linked) project1.firmware_path = "/tmp/Foo";
  const project2 = makeProject(2, "Beta Bench", "broken");
  const states: Record<string, ProjectState> = {
    "/projects/1/state": makeState(project1),
    "/projects/2/state": makeState(project2),
  };
  const serialStatus = {
    state: "disconnected",
    selected_port: null,
    device_identity: null,
    baud_rate: null,
    active_session_id: null,
    last_successful_connection: null,
    last_error_code: null,
    last_error: null,
    recovery_action: null,
    reconnect_attempt: 0,
    reconnect_attempts_max: 0,
    available_actions: [],
  };
  vi.stubGlobal("WebSocket", FakeSocket);
  vi.stubGlobal(
    "fetch",
    vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const raw = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      const path = new URL(raw, "http://localhost").pathname.replace("/api/v1", "");
      const json = (data: unknown) =>
        Promise.resolve(new Response(JSON.stringify(data), { status: 200, headers: { "Content-Type": "application/json" } }));
      if (path === "/projects") return json([project1, project2]);
      if (path === "/settings/evidence-limits") return json({ max_bytes: 10485760, extensions: [".txt", ".png"] });
      if (path in states) return json(states[path]);
      if (path === "/devices/serial-ports") return json([]);
      if(path==="/projects/1/arduino-benchmark/compare"&&init?.method==="POST"){
        expect(JSON.parse(typeof init.body==="string"?init.body:"")).toEqual({baseline_evidence_id:51,candidate_evidence_id:52});
        return json({project_id:1,sketch_path:"/tmp/Foo",baseline_evidence_id:51,candidate_evidence_id:52,
          baseline_board:"arduino:avr:uno",candidate_board:"arduino:avr:uno",baseline_outcome:"reported_success",candidate_outcome:"reported_failure",
          candidate_error_class:"build_failed",toolchain_relation:"same_reported",source_relation:"changed",manifest_available:true,
          comparison_sha256:"c".repeat(64),baseline_receipt_sha256:"d".repeat(64),candidate_receipt_sha256:"e".repeat(64),saved_source_sha256:"b".repeat(64),
          added_files:[],removed_files:[],changed_files:["Config.h"],candidate_saved_bytes:"match",
          next_safe_test:"Review changed files and compiler error. Do not change wiring.",limitations:["No hardware test performed."]});
      }
      if(path==="/projects/1/arduino-benchmark/save"&&init?.method==="POST"){
        expect(JSON.parse(typeof init.body==="string"?init.body:"")).toEqual({baseline_evidence_id:51,candidate_evidence_id:52,comparison_sha256:"c".repeat(64)});
        return json({id:54,project_id:1,include_in_ai_context:false});
      }
      if (path === "/projects/1/arduino-source/check" && init?.method==="POST") {
        expect(linked).toBe(true);
        return json({project_id:1,sketch_path:"/tmp/Foo",captured_at:"2026-12-28T13:00:00Z",source_sha256:"a".repeat(64),
          source_scope:"sketch-tree",files:[{relative_path:"Foo.ino",sha256:"b".repeat(64),bytes:20}],
          scope:"Saved disk bytes at check time; not unsaved buffers, build dependencies, or hardware."});
      }
      if (path === "/projects/1/arduino-inbox" && init?.method !== "POST") return json(inbox);
      if (path.startsWith("/projects/1/arduino-inbox/") && path.endsWith("/archive") && init?.method==="POST") {
        const digest=path.split("/")[4];
        const index=inbox.findIndex(row=>row.digest===digest && row.status==="attached");
        expect(index).toBeGreaterThanOrEqual(0);
        if(index>=0)inbox.splice(index,1);
        return Promise.resolve(new Response(null,{status:204}));
      }
      if (path.startsWith("/projects/1/arduino-inbox/") && path.endsWith("/import") && init?.method==="POST") {
        const digest=path.split("/")[4];
        const item=inbox.find(row=>row.digest===digest);
        expect(item?.status).toBe("pending");
        if (item) {item.status="attached"; item.evidence_id=43;}
        return json({id:43,project_id:1,include_in_ai_context:false});
      }
      if (path === "/projects/1/arduino-inbox/import-latest" && init?.method === "POST") {
        expect(linked).toBe(true);
        return json({id: 43, project_id: 1, include_in_ai_context: false});
      }
      if (path === "/projects/1/evidence" && init?.method === "POST") {
        expect(init.body).toBeInstanceOf(FormData);
        const form = init.body as FormData;
        expect(form.get("include_in_ai_context")).toBe("false");
        expect(form.get("type")).toBe("serial_log");
        expect(form.get("title")).toBe("Arduino output (operator pasted)");
        return json({id: 42, project_id: 1});
      }
      if (path === "/projects/1/evidence") return json(buildEvidence);
      if (path.endsWith("/serial/status")) return json(serialStatus);
      if (path.endsWith("/serial/sessions") || path.endsWith("/timeline") || path.endsWith("/evidence") || path.endsWith("/jobs")) {
        return json([]);
      }
      return json([]);
    }),
  );
}

function RouteDriver() {
  const navigate = useNavigate();
  return (
    <div>
      <button type="button" onClick={() => { void navigate("/projects/1"); }}>
        Switch to project 1
      </button>
      <button type="button" onClick={() => { void navigate("/projects/2"); }}>
        Switch to project 2
      </button>
    </div>
  );
}

function renderApp(initialPath: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[initialPath]}>
        <RouteDriver />
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

afterEach(() => {
  writeBenchPreference(null);
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  act(() => {
    useUiStore.getState().setProjectScope(null);
    useUiStore.getState().resetProjectUi();
    useUiStore.setState({ toasts: [] });
  });
});

describe("local UI project scope", () => {
  it("clears project-scoped selection and component-local workspace UI when switching projects", async () => {
    installBackend();
    const user = userEvent.setup();
    renderApp("/projects/1");

    expect(await screen.findByRole("region", { name: "Project state" })).toHaveTextContent("Alpha Bench");
    await user.click(screen.getByRole("button", { name: /Report a symptom/i }));
    expect(screen.getByLabelText("What happens instead?")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save checkpoint" }));
    expect(screen.getByRole("dialog", { name: "Save known-good checkpoint" })).toBeInTheDocument();

    act(() => {
      useUiStore.getState().selectEvidence(12);
      useUiStore.getState().setSerialPaused(true);
      useUiStore.getState().setSerialAutoScroll(false);
      useUiStore.getState().setSerialFilter("panic");
    });
    expect(useUiStore.getState()).toMatchObject({
      selectedEvidenceId: 12,
      bottomTab: "evidence",
      serialPaused: true,
      serialAutoScroll: false,
      serialFilter: "panic",
    });

    await user.click(screen.getByRole("button", { name: "Switch to project 2" }));

    expect(await screen.findByRole("region", { name: "Project state" })).toHaveTextContent("Beta Bench");
    await waitFor(() => expect(useUiStore.getState().selectedEvidenceId).toBeNull());
    expect(useUiStore.getState()).toMatchObject({
      bottomTab: "serial",
      serialPaused: false,
      serialAutoScroll: true,
      serialFilter: "",
    });
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("What happens instead?")).not.toBeInTheDocument();
  });

  it("supports roving keyboard focus and labelled instrument tabs without crossing project scope", async () => {
    installBackend();
    const user = userEvent.setup();
    renderApp("/projects/1");
    await screen.findByRole("region", { name: "Project state" });
    const tablist = screen.getByRole("tablist", { name: "Workspace instruments" });
    const serial = within(tablist).getByRole("tab", { name: "Serial monitor" });
    const evidence = within(tablist).getByRole("tab", { name: "Evidence" });
    const firmware = within(tablist).getByRole("tab", { name: "Toolchain" });
    expect(serial).toHaveAttribute("tabindex", "0");
    expect(evidence).toHaveAttribute("tabindex", "-1");
    serial.focus();
    await user.keyboard("{ArrowRight}");
    expect(evidence).toHaveFocus();
    expect(evidence).toHaveAttribute("aria-selected", "true");
    const panel = screen.getByRole("tabpanel", { name: "Evidence" });
    expect(panel.id).toBe(evidence.getAttribute("aria-controls"));
    await user.keyboard("{End}");
    expect(firmware).toHaveFocus();
    expect(screen.getByRole("tabpanel", { name: "Toolchain" })).toBeInTheDocument();
    await user.keyboard("{ArrowRight}");
    expect(serial).toHaveFocus();
    await user.keyboard("{ArrowLeft}");
    expect(firmware).toHaveFocus();
    await user.keyboard("{Home}");
    expect(serial).toHaveFocus();
    await user.keyboard("{ArrowRight}");
    expect(evidence).toHaveFocus();
    await user.click(screen.getByRole("button", { name: "Switch to project 2" }));
    await waitFor(() => expect(screen.getByRole("region", { name: "Project state" })).toHaveTextContent("Beta Bench"));
    expect(screen.getByRole("tab", { name: "Serial monitor" })).toHaveAttribute("aria-selected", "true");
    expect(screen.getByRole("tabpanel", { name: "Serial monitor" })).toBeInTheDocument();
  });

  it("shows only complete project-scoped build receipts and opens local evidence", async () => {
    const receipt = {
      format: "lkg-external-build-receipt-v1", recorded_at: "2026-12-28T07:24:43+00:00",
      tool: "arduino-cli", tool_version: "1.6.0", board_fqbn: "arduino:avr:uno",
      platform_version: "1.8.8", sketch: "Example.ino", source_sha256: "a".repeat(64), source_scope: "sketch-tree",
      exit_code: 1, success: false, error_class: "host_toolchain_architecture", error: "Host architecture",
      upload_performed: false, physical_test_performed: false,
    };
    const item = { id: 10, project_id: 1, title: "Arduino build", type: "serial_log", created_at: "2026-12-28T07:24:43Z",
      source: "local_upload", file_path: "receipt.json", mime_type: "application/json", extraction_status: "complete",
      extracted_text: JSON.stringify(receipt), extraction_metadata: {}, include_in_ai_context: false };
    installBackend([item, { ...item, id: 11, project_id: 2 }, { ...item, id: 12, extraction_status: "pending" }, {
      ...item, id: 13, extracted_text: JSON.stringify({...receipt, upload_performed: true}),
    }]);
    const user = userEvent.setup();
    renderApp("/projects/1");
    await screen.findByRole("region", { name: "Project state" });
    await user.click(screen.getByRole("tab", { name: "Toolchain" }));
    const card = await screen.findByRole("article", {name: "Build receipt 10"});
    expect(card).toHaveTextContent("Host compiler architecture");
    expect(card).toHaveTextContent("physical test not performed");
    expect(screen.queryByRole("article", {name: "Build receipt 11"})).not.toBeInTheDocument();
    expect(screen.queryByRole("article", {name: "Build receipt 12"})).not.toBeInTheDocument();
    expect(screen.queryByRole("article", {name: "Build receipt 13"})).not.toBeInTheDocument();
    await user.click(within(card).getByRole("button", {name: "Inspect local receipt #10"}));
    expect(useUiStore.getState().selectedEvidenceId).toBe(10);
    expect(screen.getByRole("tab", {name: "Evidence"})).toHaveAttribute("aria-selected", "true");
    await user.click(screen.getByRole("button", {name: "Switch to project 2"}));
    await waitFor(() => expect(screen.getByRole("region", {name: "Project state"})).toHaveTextContent("Beta Bench"));
    await user.click(screen.getByRole("tab", {name: "Toolchain"}));
    expect(await screen.findByText("No validated-format build receipts attached yet.")).toBeInTheDocument();
  });

  it("imports a reviewed Arduino error only on explicit matching project action", async () => {
    const receipt = {format:"lkg-arduino-diagnostic-v1",origin:"arduino-ide-extension",
      captured_at:"2026-12-28T12:00:00Z",sketch_path:"/tmp/Foo",board_fqbn:"arduino:avr:uno", selected_port:null,
      output:"bad CPU type in executable",error_class:"host_architecture",
      scope:"Operator-reviewed copied output; not an attested latest Verify, upload or hardware test."};
    const item = {id:43,project_id:1,title:"Arduino copied output",type:"error_message",created_at:"2026-12-28T12:00:00Z",
      source:"user",file_path:"receipt.json",mime_type:"application/json",extraction_status:"complete",
      extracted_text:JSON.stringify(receipt),extraction_metadata:{},include_in_ai_context:false};
    installBackend([item,{...item,id:44,project_id:2}],true);
    const user = userEvent.setup();
    renderApp("/projects/1");
    await screen.findByRole("region",{name:"Project state"});
    await user.click(screen.getByRole("tab",{name:"Toolchain"}));
    expect(await screen.findByRole("article",{name:"Arduino diagnostic 43"})).toHaveTextContent("Host compiler architecture");
    expect(screen.queryByRole("article",{name:"Arduino diagnostic 44"})).not.toBeInTheDocument();
    const requests=()=>vi.mocked(fetch).mock.calls.filter(([input])=>(typeof input === "string" ? input : input instanceof URL ? input.href : input.url).includes("arduino-inbox/import-latest"));
    expect(requests()).toHaveLength(0);
    await user.click(screen.getByRole("button",{name:"Import latest Arduino error"}));
    expect(await screen.findByText(/Evidence #43 saved locally/)).toBeInTheDocument();
    expect(requests()).toHaveLength(1);
    await user.click(screen.getByRole("button",{name:"Switch to project 2"}));
    await waitFor(()=>expect(screen.getByRole("region",{name:"Project state"})).toHaveTextContent("Beta Bench"));
    await user.click(screen.getByRole("tab",{name:"Toolchain"}));
    expect(screen.getByRole("button",{name:"Import latest Arduino error"})).toBeDisabled();
    expect(screen.queryByRole("article",{name:"Arduino diagnostic 43"})).not.toBeInTheDocument();
  });

  it("opens history explicitly and attaches an older selected digest, not the newest receipt", async () => {
    const older = "a".repeat(64), newer="b".repeat(64), removed="c".repeat(64);
    installBackend([],true,[
      {digest:newer,captured_at:"2026-12-28T12:10:00Z",board_fqbn:"arduino:avr:uno",error_class:"source_or_library",status:"pending"},
      {digest:older,captured_at:"2026-12-28T12:00:00Z",board_fqbn:"arduino:avr:uno",error_class:"host_architecture",status:"pending"},
      {digest:removed,captured_at:"2026-12-28T11:59:00Z",board_fqbn:"arduino:avr:uno",error_class:"unknown",status:"removed",evidence_id:41}
    ]);
    const user=userEvent.setup();
    renderApp("/projects/1");
    await screen.findByRole("region",{name:"Project state"});
    await user.click(screen.getByRole("tab",{name:"Toolchain"}));
    const calls=()=>vi.mocked(fetch).mock.calls.map(([input])=>typeof input==="string"?input:input instanceof URL?input.href:input.url);
    expect(calls().some(url=>url.endsWith("/arduino-inbox"))).toBe(false);
    await user.click(screen.getByRole("button",{name:"Review Arduino inbox"}));
    const olderRow=await screen.findByRole("article",{name:"Inbox receipt aaaaaaaa"});
    expect(olderRow).toHaveTextContent("Host compiler architecture");
    expect(screen.getByRole("article",{name:"Inbox receipt cccccccc"})).toHaveTextContent("Not restored automatically");
    await user.click(within(olderRow).getByRole("button",{name:"Attach reviewed receipt aaaaaaaa"}));
    await waitFor(()=>expect(screen.getByRole("article",{name:"Inbox receipt aaaaaaaa"})).toHaveTextContent("Attached"));
    expect(calls().some(url=>url.endsWith(`/${older}/import`))).toBe(true);
    expect(calls().some(url=>url.endsWith(`/${newer}/import`))).toBe(false);
    expect(screen.getByRole("article",{name:"Inbox receipt bbbbbbbb"})).toHaveTextContent("Ready to attach");
    const attachedRow=screen.getByRole("article",{name:"Inbox receipt aaaaaaaa"});
    await user.click(within(attachedRow).getByRole("button",{name:"Archive staged copy"}));
    expect(calls().some(url=>url.endsWith(`/${older}/archive`))).toBe(false);
    await user.click(within(attachedRow).getByRole("button",{name:"Keep in inbox"}));
    expect(attachedRow).toHaveTextContent("Attached");
    await user.click(within(attachedRow).getByRole("button",{name:"Archive staged copy"}));
    await user.click(within(attachedRow).getByRole("button",{name:"Confirm archive"}));
    await waitFor(()=>expect(screen.queryByRole("article",{name:"Inbox receipt aaaaaaaa"})).not.toBeInTheDocument());
    expect(screen.getByRole("article",{name:"Inbox receipt bbbbbbbb"})).toHaveTextContent("Ready to attach");

    await user.click(screen.getByRole("button",{name:"Switch to project 2"}));
    await waitFor(()=>expect(screen.getByRole("region",{name:"Project state"})).toHaveTextContent("Beta Bench"));
    await user.click(screen.getByRole("tab",{name:"Toolchain"}));
    expect(screen.getByRole("button",{name:"Review Arduino inbox"})).toBeDisabled();
    expect(screen.queryByRole("article",{name:"Inbox receipt aaaaaaaa"})).not.toBeInTheDocument();
  });

  it("compares only an explicitly checked saved sketch, without confusing source match and build success", async()=>{
    const rec={format:"lkg-external-build-receipt-v1",recorded_at:"2026-12-28T12:00:00Z",tool:"arduino-cli",tool_version:"1.6.0",
      board_fqbn:"arduino:avr:uno",platform_version:"1.8.8",sketch:"Foo.ino",source_sha256:"a".repeat(64),source_scope:"sketch-tree",
      exit_code:1,success:false,error_class:"host_toolchain_architecture",error:"Host architecture",upload_performed:false,physical_test_performed:false};
    const item={id:11,project_id:1,title:"Build",type:"error_message",created_at:"2026-12-28T12:00:00Z",source:"user",file_path:"receipt.json",
      mime_type:"application/json",extraction_status:"complete",extraction_metadata:{},extracted_text:JSON.stringify(rec),include_in_ai_context:false};
    installBackend([item,{...item,id:12,extracted_text:JSON.stringify({...rec,source_sha256:"c".repeat(64)})},
      {...item,id:13,extracted_text:JSON.stringify({...rec,sketch:"Other.ino"})}],true);
    const user=userEvent.setup();
    renderApp("/projects/1");
    await screen.findByRole("region",{name:"Project state"});
    await user.click(screen.getByRole("tab",{name:"Toolchain"}));
    expect(screen.queryByText("Saved bytes match reported fingerprint")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button",{name:"Check saved sketch"}));
    expect(await screen.findByText("Saved bytes match reported fingerprint")).toBeInTheDocument();
    expect(screen.getByRole("article",{name:"Build receipt 11"})).toHaveTextContent("Reported build failed");
    expect(screen.getByRole("article",{name:"Build receipt 12"})).toHaveTextContent("Saved bytes differ from reported fingerprint");
    expect(screen.getByRole("article",{name:"Build receipt 13"})).toHaveTextContent("Not comparable to this sketch-tree check");
    await user.click(screen.getByRole("button",{name:"Switch to project 2"}));
    await waitFor(()=>expect(screen.getByRole("region",{name:"Project state"})).toHaveTextContent("Beta Bench"));
    await user.click(screen.getByRole("tab",{name:"Toolchain"}));
    expect(screen.getByRole("button",{name:"Check saved sketch"})).toBeDisabled();
    expect(screen.queryByText("Saved bytes match reported fingerprint")).not.toBeInTheDocument();
  });

  it("requires a distinct reported successful baseline and scoped candidate before running a local benchmark", async()=>{
    const receipt={format:"lkg-external-build-receipt-v1",recorded_at:"2026-12-28T12:00:00Z",tool:"arduino-cli",tool_version:"1.6.0",
      board_fqbn:"arduino:avr:uno",platform_version:"1.8.8",sketch:"Foo.ino",source_sha256:"a".repeat(64),source_scope:"sketch-tree",
      exit_code:0,success:true,error_class:"none",error:"",upload_performed:false,physical_test_performed:false};
    const item={id:51,project_id:1,title:"Baseline",type:"error_message",created_at:"2026-12-28T12:00:00Z",source:"user",file_path:"receipt.json",
      mime_type:"application/json",extraction_status:"complete",extraction_metadata:{},extracted_text:JSON.stringify(receipt),include_in_ai_context:false};
    const failed={...receipt,exit_code:1,success:false,error_class:"build_failed",error:"Build failed",source_sha256:"b".repeat(64)};
    installBackend([item,{...item,id:52,extracted_text:JSON.stringify(failed)},{...item,id:53,project_id:2}],true);
    const user=userEvent.setup();
    renderApp("/projects/1");
    await screen.findByRole("region",{name:"Project state"});
    await user.click(screen.getByRole("tab",{name:"Toolchain"}));
    const panel=await screen.findByRole("region",{name:"Arduino compile benchmark"});
    const compare=within(panel).getByRole("button",{name:"Compare compile receipts"});
    expect(compare).toBeDisabled();
    await user.selectOptions(within(panel).getByLabelText("Compile-success baseline"),"51");
    expect(compare).toBeDisabled();
    expect(within(panel).queryByRole("option",{name:/#53/})).not.toBeInTheDocument();
    await user.selectOptions(within(panel).getByLabelText("Candidate build"),"52");
    await user.click(compare);
    const result=await screen.findByRole("article",{name:"Compile benchmark result"});
    expect(result).toHaveTextContent("Config.h");
    expect(result).toHaveTextContent("Do not change wiring");
    expect(result).toHaveTextContent("Candidate reported build failure");
    await user.click(within(result).getByRole("button",{name:"Save benchmark to project"}));
    expect(await screen.findByText(/Benchmark evidence #54 saved locally/)).toBeInTheDocument();

    await user.click(screen.getByRole("button",{name:"Switch to project 2"}));
    await waitFor(()=>expect(screen.getByRole("region",{name:"Project state"})).toHaveTextContent("Beta Bench"));
    await user.click(screen.getByRole("tab",{name:"Toolchain"}));
    expect(screen.queryByRole("article",{name:"Compile benchmark result"})).not.toBeInTheDocument();
  });

  it("presents a compact project-scoped companion and saves only explicitly pasted output locally", async () => {
    installBackend();
    const user = userEvent.setup();
    renderApp("/projects/1");
    await screen.findByRole("region", {name:"Project state"});
    await user.click(screen.getByRole("link",{name:"Bench companion"}));
    expect(await screen.findByRole("main",{name:"Bench companion"})).toHaveTextContent("Alpha Bench");
    expect(screen.queryByRole("navigation",{name:"Primary"})).not.toBeInTheDocument();
    expect(screen.getByRole("button",{name:"Save output locally"})).toBeDisabled();
    await user.type(screen.getByLabelText("Paste Arduino output"),"bad CPU type in executable");
    await user.click(screen.getByRole("button",{name:"Save output locally"}));
    expect(await screen.findByText(/Evidence #42 saved locally/)).toBeInTheDocument();
    expect(screen.getByLabelText("Paste Arduino output")).toHaveValue("");
    await user.click(screen.getByRole("button",{name:"Full workspace"}));
    expect(await screen.findByRole("region",{name:"Project state"})).toHaveTextContent("Alpha Bench");
  });

  it("reopens an explicitly remembered native project without connecting hardware", async () => {
    installBackend();
    const invoke = vi.fn(() => Promise.resolve());
    vi.stubGlobal("__TAURI__", {core:{invoke}});
    expect(writeBenchPreference(1)).toBe(true);
    const user = userEvent.setup();
    renderApp("/");
    expect(await screen.findByRole("main",{name:"Bench companion"})).toHaveTextContent("Alpha Bench");
    await waitFor(()=>expect(invoke).toHaveBeenCalledWith("set_bench_overlay",{enabled:true}));
    expect(screen.getByLabelText("Reopen companion for this project on launch")).toBeChecked();
    await user.click(screen.getByLabelText("Reopen companion for this project on launch"));
    expect(readBenchPreference()).toBeNull();
    const textarea=screen.getByLabelText("Paste Arduino output");
    const long="a".repeat(12001);
    fireEvent.change(textarea,{target:{value:long}});
    expect(textarea).toHaveValue(long);
    expect(screen.getByRole("button",{name:"Save output locally"})).toBeDisabled();
    expect(screen.getByRole("alert")).toHaveTextContent("nothing has been truncated or saved");
    await user.click(screen.getByRole("button",{name:"Full workspace"}));
    expect(await screen.findByRole("region",{name:"Project state"})).toHaveTextContent("Alpha Bench");
    const calls=vi.mocked(fetch).mock.calls;
    expect(calls.some(([input,init])=>(typeof input === "string" ? input : input instanceof URL ? input.href : input.url).includes("/serial/connect")&&init?.method==="POST")).toBe(false);
  });

  it("keeps left-nav links on existing routes and preserves project identity and status", async () => {
    installBackend();
    renderApp("/projects/1");

    expect(await screen.findByRole("region", { name: "Project state" })).toHaveTextContent("Alpha Bench");
    expect(screen.getByRole("link", { name: "LastKnownGood" })).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Current project" })).toHaveTextContent("Alpha Bench");
    expect(screen.getByRole("region", { name: "Current project" })).toHaveTextContent("working");
    expect(screen.getByRole("region", { name: "Current project" })).toHaveTextContent("Serial idle");

    const nav = screen.getByRole("navigation", { name: "Primary" });
    const hrefs = within(nav)
      .getAllByRole("link")
      .map((link) => link.getAttribute("href"));
    expect(hrefs).toEqual([
      "/",
      "/projects/1",
      "/projects/1/bench",
      "/projects/1/checkpoints",
      "/projects/1/jobs",
      "/projects/1/assistant",
      "/projects/1/settings",
      "/capture-inbox",
      "/settings",
      "/recovery",
      "/help",
    ]);

    const existingRoutes = [
      /^\/$/,
      /^\/projects\/new$/,
      /^\/projects\/\d+$/,
      /^\/projects\/\d+\/bench$/,
      /^\/projects\/\d+\/checkpoints$/,
      /^\/projects\/\d+\/jobs$/,
      /^\/projects\/\d+\/assistant$/,
      /^\/projects\/\d+\/settings$/,
      /^\/capture-inbox$/,
      /^\/settings$/,
      /^\/recovery$/,
      /^\/help$/,
    ];
    for (const href of hrefs) {
      expect(existingRoutes.some((pattern) => pattern.test(href ?? ""))).toBe(true);
    }
  });
});
