import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type {
  ContextSnapshot,
  ContextVersion,
  ContextVersionSummary,
  Conversation,
  ConversationMessage,
  DiagnosisReviewPreview,
  Evidence,
  MessageKind,
  Observation,
  ProjectState,
} from "@shared/api";
import App from "../../App";
import { EngineeringAssistant } from "../EngineeringAssistant";

afterEach(() => vi.unstubAllGlobals());

function makeConversation(id: number, projectId = 1, title = `Conversation ${id}`, createdAt = "2026-01-01T10:00:00"): Conversation {
  return { id, project_id: projectId, title, created_at: createdAt };
}

function makeSymptom(
  id: number,
  projectId = 1,
  content = `Symptom ${id}`,
  createdAt = "2026-01-01T08:00:00",
): Observation {
  return {
    id,
    project_id: projectId,
    type: "symptom",
    content,
    author_type: "user",
    related_experiment_id: null,
    created_at: createdAt,
  };
}

function makeObservation(
  id: number,
  projectId = 1,
  type = "note",
  content = `Observation ${id}`,
): Observation {
  return {
    id,
    project_id: projectId,
    type,
    content,
    author_type: "user",
    related_experiment_id: null,
    created_at: "2026-01-01T08:30:00",
  };
}

function makeMessage(
  id: number,
  conversationId: number,
  projectId = 1,
  content = `Message ${id}`,
  kind: MessageKind = "note",
  createdAt = "2026-01-01T10:00:00",
): ConversationMessage {
  return { id, project_id: projectId, conversation_id: conversationId, kind, author_type: "user", content, created_at: createdAt };
}

function makeEvidence(id: number, projectId = 1, overrides: Partial<Evidence> = {}): Evidence {
  return {
    id,
    project_id: projectId,
    type: "notes",
    title: `Evidence ${id}`,
    file_path: `/private/secret/evidence-${id}.txt`,
    mime_type: "text/plain",
    checksum: `checksum-${id}`,
    source: "user",
    include_in_ai_context: true,
    created_at: "2026-01-01T09:00:00",
    extracted_text: `PRIVATE EXTRACT ${id}`,
    extraction_status: "complete",
    extraction_metadata: {},
    ...overrides,
  };
}

function makeDigest(id: number): string {
  return id.toString(16).padStart(64, "0");
}

function makeVersion(
  id: number,
  projectId: number,
  conversationId: number,
  snapshot: ContextSnapshot,
  createdAt = "2026-01-02T10:00:00",
): ContextVersion {
  return { id, project_id: projectId, conversation_id: conversationId, digest: makeDigest(id), created_at: createdAt, snapshot };
}

function makeState(projectId: number): ProjectState {
  return {
    project: {
      id: projectId,
      name: `Project ${projectId}`,
      description: null,
      status: "working",
      workflow_state: "working",
      board_profile_id: null,
      board_profile: null,
      firmware_path: null,
      git_repository_path: null,
      active_serial_port: null,
      baud_rate: null,
      power_source: null,
      created_at: "2026-01-01T00:00:00",
      updated_at: "2026-01-01T00:00:00",
    },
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

interface Store {
  conversations: Conversation[];
  messages: ConversationMessage[];
  versions: ContextVersion[];
  evidence: Evidence[];
  observations: Observation[];
}

interface InstallOptions {
  conversations?: Conversation[];
  messages?: ConversationMessage[];
  versions?: ContextVersion[];
  evidence?: Record<number, Evidence[]>;
  observations?: Observation[];
}

function installBackend(initial: InstallOptions = {}) {
  const store: Store = {
    conversations: (initial.conversations ?? []).map((item) => ({ ...item })),
    messages: (initial.messages ?? []).map((item) => ({ ...item })),
    versions: (initial.versions ?? []).map((item) => ({ ...item })),
    evidence: Object.values(initial.evidence ?? {}).flat().map((item) => ({ ...item })),
    observations: (initial.observations ?? []).map((item) => ({ ...item })),
  };
  const requests: Array<{ method: string; path: string; search: string; body: unknown }> = [];
  const failures = new Map<string, { status: number; detail: string }>();
  const gates = new Map<string, Promise<void>>();

  const json = (data: unknown, status = 200) =>
    new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });

  const nextId = (items: Array<{ id: number }>) => (items.length === 0 ? 1 : Math.max(...items.map((item) => item.id)) + 1);

  const handler = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const raw = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    const url = new URL(raw, "http://localhost");
    const path = url.pathname.replace("/api/v1", "");
    const method = (init?.method ?? "GET").toUpperCase();
    const body = typeof init?.body === "string" ? (JSON.parse(init.body) as unknown) : undefined;
    requests.push({ method, path, search: url.search, body });
    const key = `${method} ${path}`;
    const gate = gates.get(key);
    if (gate) await gate;

    const stateMatch = /^\/projects\/(\d+)\/state$/.exec(path);
    if (stateMatch && method === "GET") return json(makeState(Number(stateMatch[1])));

    const failure = failures.get(key) ?? failures.get(`${method} *`);
    if (failure) return json({ detail: failure.detail }, failure.status);

    const conversationListMatch = /^\/projects\/(\d+)\/conversations$/.exec(path);
    if (conversationListMatch && method === "GET") {
      const projectId = Number(conversationListMatch[1]);
      const limit = Number(url.searchParams.get("limit") ?? "100");
      const beforeId = url.searchParams.get("before_id");
      let items = store.conversations
        .filter((item) => item.project_id === projectId)
        .sort((a, b) => b.id - a.id);
      if (beforeId) items = items.filter((item) => item.id < Number(beforeId));
      return json(items.slice(0, limit));
    }

    if (conversationListMatch && method === "POST") {
      const projectId = Number(conversationListMatch[1]);
      const rawTitle = (body as { title?: unknown } | undefined)?.title;
      const title = typeof rawTitle === "string" ? rawTitle : "";
      if (!title.trim() || title.length > 200) return json({ detail: "Invalid conversation title." }, 422);
      const created: Conversation = {
        id: nextId(store.conversations),
        project_id: projectId,
        title,
        created_at: "2026-02-01T12:00:00",
      };
      store.conversations.push(created);
      return json(created, 201);
    }

    const messagesMatch = /^\/projects\/(\d+)\/conversations\/(\d+)\/messages$/.exec(path);
    if (messagesMatch && method === "GET") {
      const projectId = Number(messagesMatch[1]);
      const conversationId = Number(messagesMatch[2]);
      const limit = Number(url.searchParams.get("limit") ?? "200");
      const afterId = url.searchParams.get("after_id");
      let items = store.messages
        .filter((item) => item.project_id === projectId && item.conversation_id === conversationId)
        .sort((a, b) => a.id - b.id);
      if (afterId) items = items.filter((item) => item.id > Number(afterId));
      return json(items.slice(0, limit));
    }

    if (messagesMatch && method === "POST") {
      const projectId = Number(messagesMatch[1]);
      const conversationId = Number(messagesMatch[2]);
      const payload = body as { kind?: MessageKind; content?: string } | undefined;
      const content = payload?.content ?? "";
      const kind = payload?.kind ?? "note";
      if (kind !== "note" && kind !== "draft") return json({ detail: "Unsupported message kind." }, 422);
      if (!content.trim() || content.length > 8000) return json({ detail: "Invalid message content." }, 422);
      const created: ConversationMessage = {
        id: nextId(store.messages),
        project_id: projectId,
        conversation_id: conversationId,
        kind,
        author_type: "user",
        content,
        created_at: "2026-02-01T12:01:00",
      };
      store.messages.push(created);
      return json(created, 201);
    }

    const versionsMatch = /^\/projects\/(\d+)\/conversations\/(\d+)\/context-versions$/.exec(path);
    if (versionsMatch && method === "GET") {
      const projectId = Number(versionsMatch[1]);
      const conversationId = Number(versionsMatch[2]);
      const limit = Number(url.searchParams.get("limit") ?? "50");
      const beforeId = url.searchParams.get("before_id");
      let items = store.versions
        .filter((item) => item.project_id === projectId && item.conversation_id === conversationId)
        .sort((a, b) => b.id - a.id);
      if (beforeId) items = items.filter((item) => item.id < Number(beforeId));
      const summaries: ContextVersionSummary[] = items.slice(0, limit).map(({ snapshot: _snapshot, ...summary }) => summary);
      return json(summaries);
    }

    if (versionsMatch && method === "POST") {
      const projectId = Number(versionsMatch[1]);
      const conversationId = Number(versionsMatch[2]);
      const payload = body as { message_ids?: number[]; evidence_ids?: number[] };
      const messageIds = payload?.message_ids ?? [];
      const evidenceIds = payload?.evidence_ids ?? [];
      if (messageIds.length === 0 || new Set(messageIds).size !== messageIds.length) {
        return json({ detail: "Invalid message selection." }, 422);
      }
      if (new Set(evidenceIds).size !== evidenceIds.length || evidenceIds.length > 20) {
        return json({ detail: "Invalid evidence selection." }, 422);
      }
      const selectedMessages = store.messages
        .filter((item) => item.project_id === projectId && item.conversation_id === conversationId && messageIds.includes(item.id))
        .sort((a, b) => a.id - b.id);
      if (selectedMessages.length !== messageIds.length) {
        return json({ detail: "All selected messages must belong to this conversation." }, 422);
      }
      const selectedEvidence = store.evidence
        .filter((item) => item.project_id === projectId && !item.deleted_at && evidenceIds.includes(item.id))
        .sort((a, b) => a.id - b.id);
      if (selectedEvidence.length !== evidenceIds.length) {
        return json({ detail: "All selected evidence must belong to this project and not be deleted." }, 422);
      }
      const snapshot: ContextSnapshot = {
        schema_version: 1,
        project_id: projectId,
        conversation_id: conversationId,
        messages: selectedMessages.map((item) => ({
          id: item.id,
          kind: item.kind,
          author_type: "user",
          content: item.content,
        })),
        evidence: selectedEvidence.map((item) => ({ id: item.id, checksum: item.checksum })),
      };
      const created = makeVersion(nextId(store.versions), projectId, conversationId, snapshot, "2026-02-01T12:05:00");
      store.versions.push(created);
      return json(created, 201);
    }

    const versionDetailMatch = /^\/projects\/(\d+)\/conversations\/(\d+)\/context-versions\/(\d+)$/.exec(path);
    if (versionDetailMatch && method === "GET") {
      const projectId = Number(versionDetailMatch[1]);
      const conversationId = Number(versionDetailMatch[2]);
      const versionId = Number(versionDetailMatch[3]);
      const version = store.versions.find(
        (item) => item.id === versionId && item.project_id === projectId && item.conversation_id === conversationId,
      );
      if (!version) return json({ detail: "Context version not found." }, 404);
      return json(version);
    }

    const evidenceMatch = /^\/projects\/(\d+)\/evidence$/.exec(path);
    if (evidenceMatch && method === "GET") {
      const projectId = Number(evidenceMatch[1]);
      return json(store.evidence.filter((item) => item.project_id === projectId));
    }

    const observationsMatch = /^\/projects\/(\d+)\/observations$/.exec(path);
    if (observationsMatch && method === "GET") {
      const projectId = Number(observationsMatch[1]);
      return json(store.observations.filter((item) => item.project_id === projectId));
    }

    const reviewMatch =
      /^\/projects\/(\d+)\/conversations\/(\d+)\/context-versions\/(\d+)\/diagnosis-review$/.exec(path);
    if (reviewMatch && method === "POST") {
      const projectId = Number(reviewMatch[1]);
      const conversationId = Number(reviewMatch[2]);
      const versionId = Number(reviewMatch[3]);
      const version = store.versions.find(
        (item) => item.id === versionId && item.project_id === projectId && item.conversation_id === conversationId,
      );
      if (!version) return json({ detail: "Context version not found." }, 404);
      const payload = body as { symptom_observation_id?: number; include_serial?: boolean } | undefined;
      const symptom = store.observations.find(
        (item) => item.id === payload?.symptom_observation_id && item.project_id === projectId && item.type === "symptom",
      );
      if (!symptom) {
        return json(
          { detail: "Select an existing symptom observation for this project before reviewing frozen context." },
          409,
        );
      }
      const includeSerial = payload?.include_serial === true;
      const snapshot = version.snapshot;
      const selectedEvidence: Evidence[] = [];
      for (const reference of snapshot.evidence) {
        const row = store.evidence.find((item) => item.id === reference.id);
        if (!row) return json({ detail: `Selected evidence #${reference.id} is no longer available.` }, 409);
        if (row.project_id !== projectId) {
          return json({ detail: `Selected evidence #${reference.id} no longer belongs to this project.` }, 409);
        }
        if (row.deleted_at) {
          return json(
            { detail: `Selected evidence #${reference.id} was deleted; create a new context version without it.` },
            409,
          );
        }
        if (!row.include_in_ai_context) {
          return json(
            {
              detail:
                `Selected evidence #${reference.id} is no longer eligible for diagnosis (excluded in evidence settings). ` +
                "Re-enable it or create a new context version; it is not silently omitted.",
            },
            409,
          );
        }
        if (row.checksum !== reference.checksum) {
          return json(
            { detail: `Selected evidence #${reference.id} no longer matches the frozen checksum; create a new context version.` },
            409,
          );
        }
        selectedEvidence.push(row);
      }
      let reviewRedactions = 0;
      const reviewMessages = snapshot.messages.map((message) => {
        let content = message.content;
        content = content.replace(/(password|token|secret)=(\S+)/g, (_match, key: string) => {
          reviewRedactions += 1;
          return `${key}=[REDACTED]`;
        });
        return { id: message.id, kind: message.kind, author_type: "user" as const, content };
      });
      const includedEvidence = selectedEvidence.map((row) => ({
        id: row.id,
        title: row.title,
        mime_type: row.mime_type,
        extraction_status: row.extraction_status,
        included: true,
        reason: null,
        truncated: false,
      }));
      const includedIds = new Set(selectedEvidence.map((row) => row.id));
      const excludedEvidence = store.evidence
        .filter((row) => row.project_id === projectId && !row.deleted_at && !includedIds.has(row.id))
        .map((row) => ({
          id: row.id,
          title: row.title,
          mime_type: row.mime_type,
          extraction_status: row.extraction_status,
          included: false,
          reason: row.include_in_ai_context
            ? "Removed from this diagnosis request."
            : "Excluded in the evidence settings.",
          truncated: false,
        }));
      const imageEvidence = selectedEvidence.filter((row) => (row.mime_type ?? "").startsWith("image/"));
      const imageBytes = imageEvidence.length * 16;
      const baseCharacters = 240 + symptom.content.length;
      const preview: DiagnosisReviewPreview = {
        mode: "offline_demo",
        provider: "mock",
        model: "mock-diagnosis-1",
        transmission_required: false,
        context: {
          project: { id: projectId, name: `Project ${projectId}` },
          symptom: symptom.content,
          pin_assignments: {},
          recent_changes: [],
          serial_excerpt: includeSerial ? ["BOOT OK"] : [],
          evidence_summary: includedEvidence.map((item) => ({ id: item.id, title: item.title })),
          previous_experiments: [],
          last_known_good: null,
          redactions_applied: 0,
        },
        included_evidence: includedEvidence,
        excluded_evidence: excludedEvidence,
        include_serial: includeSerial,
        serial_line_count: includeSerial ? 1 : 0,
        image_count: imageEvidence.length,
        image_bytes: imageBytes,
        redactions_applied: reviewRedactions,
        estimated_characters: baseCharacters,
        estimated_tokens: Math.ceil(baseCharacters / 4),
        context_limit_characters: 8000,
        within_context_budget: true,
        preview_digest: makeDigest(500 + versionId),
        local_only: true,
        consent_for_diagnosis: false,
        submission_allowed: false,
        context_version_id: version.id,
        context_version_digest: version.digest,
        review_input_authority: "user_authored_context_only",
        review_messages: reviewMessages,
        review_redactions_applied: reviewRedactions,
      };
      return json(preview);
    }

    return json({ detail: `Unhandled ${method} ${path}` }, 404);
  };

  vi.stubGlobal("fetch", vi.fn(handler));
  return { store, requests, failures, gates };
}

function renderAssistant(path = "/projects/1/assistant") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path="/projects/:projectId/assistant" element={<EngineeringAssistant />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function renderApp(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function RouteDriver() {
  const navigate = useNavigate();
  return (
    <div>
      <button type="button" onClick={() => void navigate("/projects/1/assistant")}>
        Go project 1 assistant
      </button>
      <button type="button" onClick={() => void navigate("/projects/2/assistant")}>
        Go project 2 assistant
      </button>
    </div>
  );
}

function renderScopedAssistant(path = "/projects/1/assistant") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <RouteDriver />
        <Routes>
          <Route path="/projects/:projectId/assistant" element={<EngineeringAssistant />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

function deferred() {
  let resolve: () => void = () => undefined;
  const promise = new Promise<void>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

describe("EngineeringAssistant", () => {
  it("registers the project-scoped route and navigation link without simulating AI replies", async () => {
    const backend = installBackend({
      conversations: [makeConversation(1, 1, "Bench notes")],
      messages: [makeMessage(1, 1, 1, "Check 3V3 rail.", "note")],
    });
    renderApp("/projects/1/assistant");

    expect(await screen.findByRole("heading", { name: "Engineering Assistant" })).toBeInTheDocument();
    const nav = screen.getByRole("navigation", { name: "Primary" });
    const link = within(nav).getByRole("link", { name: "Engineering Assistant" });
    expect(link).toHaveAttribute("href", "/projects/1/assistant");
    expect(link).toHaveClass("active");

    expect(await screen.findByRole("heading", { name: "Bench notes" })).toBeInTheDocument();
    expect(screen.getByText(/Local-only conversation workspace/)).toHaveTextContent("No AI model is called, no reply is simulated");
    expect(screen.getByText(/not provider or cloud consent/)).toBeInTheDocument();
    expect(await screen.findByRole("article", { name: "Message 1" })).toHaveTextContent("Check 3V3 rail.");
    expect(screen.getByText("note", { selector: ".badge" })).toBeInTheDocument();
    expect(screen.queryByText(/assistant reply/i)).not.toBeInTheDocument();
    expect(backend.requests.every((request) => !request.path.includes("diagnos") && !request.path.includes("provider"))).toBe(true);
  });

  it("creates a conversation, saves explicit note and draft messages, preserves failed text, and clears only on success", async () => {
    const backend = installBackend();
    renderAssistant();
    const user = userEvent.setup();

    expect(await screen.findByText("No conversations yet.")).toBeInTheDocument();
    expect(screen.getByText("No conversation selected.")).toBeInTheDocument();

    const titleInput = screen.getByLabelText("New conversation title");
    await user.type(titleInput, "Power rail notes");
    backend.failures.set("POST /projects/1/conversations", { status: 503, detail: "Storage busy." });
    await user.click(screen.getByRole("button", { name: "Create conversation" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Storage busy.");
    expect(titleInput).toHaveValue("Power rail notes");

    backend.failures.delete("POST /projects/1/conversations");
    await user.click(screen.getByRole("button", { name: "Create conversation" }));
    expect(await screen.findByRole("heading", { name: "Power rail notes" })).toBeInTheDocument();
    expect(titleInput).toHaveValue("");
    expect(screen.getByRole("button", { name: /Power rail notes/ })).toHaveAttribute("aria-pressed", "true");

    expect(await screen.findByText("No messages yet.")).toBeInTheDocument();
    const composer = screen.getByLabelText("Message");
    await user.type(composer, "Measure the 3V3 rail at C4.");
    backend.failures.set("POST /projects/1/conversations/1/messages", { status: 503, detail: "Disk full." });
    await user.click(screen.getByRole("button", { name: "Save note" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Disk full.");
    expect(composer).toHaveValue("Measure the 3V3 rail at C4.");

    backend.failures.delete("POST /projects/1/conversations/1/messages");
    await user.click(screen.getByRole("button", { name: "Save note" }));
    expect(await screen.findByRole("article", { name: "Message 1" })).toHaveTextContent("Measure the 3V3 rail at C4.");
    expect(composer).toHaveValue("");
    expect(screen.getByText("Saved local note #1. No AI reply was generated.")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Message kind"), "draft");
    await user.type(composer, "Draft: check regulator thermal rise next.");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() =>
      expect(screen.getByRole("article", { name: "Message 2" })).toHaveTextContent("Draft: check regulator thermal rise next."),
    );
    expect(composer).toHaveValue("");
    const postBodies = backend.requests
      .filter((request) => request.method === "POST")
      .map((request) => request.body);
    expect(postBodies).toEqual(expect.arrayContaining([
      { title: "Power rail notes" },
      { kind: "note", content: "Measure the 3V3 rail at C4." },
      { kind: "draft", content: "Draft: check regulator thermal rise next." },
    ]));
    expect(screen.queryByText(/model reply/i)).not.toBeInTheDocument();
  });

  it("paginates conversations, messages, and context versions with explicit cursors", async () => {
    const conversations = Array.from({ length: 21 }, (_, index) =>
      makeConversation(21 - index, 1, `Conversation ${21 - index}`),
    );
    const newestConversationId = 21;
    const messages = Array.from({ length: 51 }, (_, index) =>
      makeMessage(index + 1, newestConversationId, 1, `Message body ${index + 1}`),
    );
    const versions = Array.from({ length: 21 }, (_, index) => {
      const id = 21 - index;
      return makeVersion(id, 1, newestConversationId, {
        schema_version: 1,
        project_id: 1,
        conversation_id: newestConversationId,
        messages: [{ id: 1, kind: "note", author_type: "user", content: "Message body 1" }],
        evidence: [],
      });
    });
    const backend = installBackend({ conversations, messages, versions });
    renderAssistant();
    const user = userEvent.setup();

    expect(await screen.findByRole("heading", { name: "Conversation 21" })).toBeInTheDocument();
    expect(screen.getByText("Conversation 21", { selector: ".assistant-conversation-title" })).toBeInTheDocument();
    expect(screen.queryByText("Conversation 1", { selector: ".assistant-conversation-title" })).not.toBeInTheDocument();
    const conversationRequest = backend.requests.find(
      (request) => request.method === "GET" && request.path === "/projects/1/conversations",
    );
    expect(conversationRequest?.search).toBe("?limit=20");

    await user.click(screen.getByRole("button", { name: "Load older conversations" }));
    expect(await screen.findByText("Conversation 1", { selector: ".assistant-conversation-title" })).toBeInTheDocument();
    expect(
      backend.requests.some(
        (request) => request.path === "/projects/1/conversations" && request.search === "?limit=20&before_id=2",
      ),
    ).toBe(true);

    expect(await screen.findByRole("article", { name: "Message 1" })).toBeInTheDocument();
    expect(screen.queryByRole("article", { name: "Message 51" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Load more messages" }));
    expect(await screen.findByRole("article", { name: "Message 51" })).toHaveTextContent("Message body 51");
    expect(backend.requests.some((request) => request.path.endsWith("/messages") && request.search === "?limit=50&after_id=50")).toBe(true);
    expect(screen.getAllByRole("article", { name: /^Message \d+$/ })).toHaveLength(51);

    expect(await screen.findByRole("article", { name: "Context version 21" })).toBeInTheDocument();
    expect(screen.queryByRole("article", { name: "Context version 1" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Load older context versions" }));
    expect(await screen.findByRole("article", { name: "Context version 1" })).toBeInTheDocument();
    expect(
      backend.requests.some(
        (request) =>
          request.path === "/projects/1/conversations/21/context-versions"
          && request.search === "?limit=20&before_id=2",
      ),
    ).toBe(true);
  });

  it("filters evidence consistently with backend eligibility and saves an immutable local snapshot with full detail and newer-evidence indicator", async () => {
    const backend = installBackend({
      conversations: [makeConversation(1, 1, "Board checkout")],
      messages: [
        makeMessage(1, 1, 1, "Observed 3V3 rail droop.", "note", "2026-01-01T10:00:00"),
        makeMessage(2, 1, 1, "Serial log shows brownout.", "draft", "2026-01-01T10:01:00"),
      ],
      evidence: {
        1: [
          makeEvidence(1, 1, { title: "Older eligible log", include_in_ai_context: true, created_at: "2026-01-01T09:00:00" }),
          makeEvidence(2, 1, { title: "Local-only eligible note", include_in_ai_context: false, created_at: "2026-01-01T11:00:00" }),
          makeEvidence(3, 1, { title: "Deleted tombstone", deleted_at: "2026-01-03T00:00:00" }),
        ],
        2: [
          makeEvidence(4, 2, { title: "Other project evidence" }),
        ],
      },
    });
    renderAssistant();
    const user = userEvent.setup();

    expect(await screen.findByRole("article", { name: "Message 1" })).toBeInTheDocument();
    const evidenceHeading = await screen.findByText("Eligible project evidence");
    expect(evidenceHeading).toBeInTheDocument();
    expect(await screen.findByLabelText(/Evidence #1/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Evidence #2/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Evidence #3/)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/Evidence #4/)).not.toBeInTheDocument();
    expect(screen.getByText(/not flagged for diagnosis cloud context, still eligible locally/)).toBeInTheDocument();

    expect(screen.getByRole("button", { name: "Save local context version" })).toBeDisabled();
    await user.click(screen.getByLabelText("Include message #1 in context"));
    await user.click(screen.getByLabelText(/Evidence #2/));
    expect(screen.getByText(/Selected: 1 message and 1 eligible evidence item/)).toBeInTheDocument();

    backend.failures.set("POST /projects/1/conversations/1/context-versions", { status: 422, detail: "Snapshot rejected." });
    await user.click(screen.getByRole("button", { name: "Save local context version" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Snapshot rejected.");
    expect(screen.getByLabelText("Include message #1 in context")).toBeChecked();
    expect(screen.getByLabelText(/Evidence #2/)).toBeChecked();
    expect(backend.requests.some((request) => request.path.endsWith("/context-versions") && request.method === "POST")).toBe(true);

    backend.failures.delete("POST /projects/1/conversations/1/context-versions");
    await user.click(screen.getByRole("button", { name: "Save local context version" }));
    expect(await screen.findByText(/Saved local frozen context version #1/)).toHaveTextContent("Nothing was sent to a model or provider.");
    const createRequest = backend.requests.find(
      (request) => request.method === "POST" && request.path.endsWith("/context-versions"),
    );
    expect(createRequest?.body).toEqual({ message_ids: [1], evidence_ids: [2] });

    const detail = await screen.findByRole("region", { name: "Snapshot 1 detail" });
    expect(detail).toHaveTextContent(makeDigest(1));
    expect(detail).toHaveTextContent("Local-only frozen context");
    expect(detail).toHaveTextContent("not consent to send data to one");
    expect(detail).toHaveTextContent("Observed 3V3 rail droop.");
    expect(detail).toHaveTextContent("checksum: checksum-2");
    expect(detail).not.toHaveTextContent("/private/secret");
    expect(detail).not.toHaveTextContent("PRIVATE EXTRACT");
    const rawSnapshot = detail.querySelector(".assistant-snapshot-json");
    expect(rawSnapshot?.textContent).toContain("\"messages\"");
    expect(rawSnapshot?.textContent).toContain("Observed 3V3 rail droop.");
    expect(rawSnapshot?.textContent).toContain("checksum-2");
    expect(rawSnapshot?.textContent).not.toContain("file_path");

    const newer = within(detail).getByLabelText("Current items not in this snapshot");
    expect(newer).toHaveTextContent("Older eligible log");
    expect(newer).toHaveTextContent("Not selected");
    expect(newer).toHaveTextContent("Message #2");
    expect(detail).not.toHaveTextContent("Serial log shows brownout.");
    expect(screen.getByRole("article", { name: "Context version 1" })).toHaveTextContent(makeDigest(1));
    expect(backend.requests.every((request) => !request.path.includes("diagnos"))).toBe(true);
  });

  it("requires explicit review when selected evidence becomes unavailable", async () => {
    const backend = installBackend({
      conversations: [makeConversation(1)],
      messages: [makeMessage(1, 1)],
      evidence: { 1: [makeEvidence(1)] },
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(<QueryClientProvider client={client}><MemoryRouter initialEntries={["/projects/1/assistant"]}>
      <Routes><Route path="/projects/:projectId/assistant" element={<EngineeringAssistant />} /></Routes>
    </MemoryRouter></QueryClientProvider>);
    const user = userEvent.setup();
    await user.click(await screen.findByLabelText("Include message #1 in context"));
    await user.click(await screen.findByLabelText(/Evidence #1/));
    expect(screen.getByRole("button", { name: "Save local context version" })).toBeEnabled();
    backend.store.evidence = [];
    await act(async () => { await client.invalidateQueries({ queryKey: ["projects", 1, "evidence"] }); });
    expect(await screen.findByText(/Some selected items are no longer available/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Save local context version" })).toBeDisabled();
    expect(backend.requests.filter((request) => request.method === "POST")).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Remove unavailable selections" }));
    await user.click(screen.getByRole("button", { name: "Save local context version" }));
    expect(await screen.findByText(/Saved local frozen context version #1/)).toBeInTheDocument();
    expect(backend.requests.find((request) => request.method === "POST")?.body).toEqual({ message_ids: [1], evidence_ids: [] });
  });

  it("shows newer eligible evidence as a newer indicator without mutating the reviewed snapshot", async () => {
    const snapshot: ContextSnapshot = {
      schema_version: 1,
      project_id: 1,
      conversation_id: 1,
      messages: [{ id: 1, kind: "note", author_type: "user", content: "Frozen note." }],
      evidence: [{ id: 1, checksum: "checksum-1" }],
    };
    installBackend({
      conversations: [makeConversation(1, 1, "Freshness")],
      messages: [makeMessage(1, 1, 1, "Frozen note."), makeMessage(2, 1, 1, "Later message.")],
      versions: [makeVersion(1, 1, 1, snapshot, "2026-01-02T10:00:00")],
      evidence: {
        1: [
          makeEvidence(1, 1, { title: "Frozen evidence", created_at: "2026-01-01T09:00:00" }),
          makeEvidence(2, 1, { title: "Brand new evidence", created_at: "2026-01-03T09:00:00" }),
        ],
      },
    });
    renderAssistant();
    const user = userEvent.setup();

    const version = await screen.findByRole("article", { name: "Context version 1" });
    await user.click(within(version).getByRole("button", { name: "Review snapshot #1" }));
    const detail = await screen.findByRole("region", { name: "Snapshot 1 detail" });
    expect(detail).toHaveTextContent("Frozen note.");
    expect(detail).not.toHaveTextContent("Later message.");
    const newer = within(detail).getByLabelText("Current items not in this snapshot");
    expect(newer).toHaveTextContent("Brand new evidence");
    expect(newer).toHaveTextContent("Newer since snapshot");
    expect(newer).toHaveTextContent("Message #2");
    expect(detail).toHaveTextContent("checksum: checksum-1");
    expect(detail.querySelector(".assistant-snapshot-json")?.textContent).toContain("\"evidence\"");
    expect(detail.querySelector(".assistant-snapshot-json")?.textContent).not.toContain("Brand new evidence");
  });

  it("scopes selections, text, and stale mutation results to project and conversation", async () => {
    const gate = deferred();
    const backend = installBackend({
      conversations: [
        makeConversation(1, 1, "Alpha A"),
        makeConversation(2, 1, "Alpha B"),
        makeConversation(3, 2, "Beta A"),
      ],
      messages: [
        makeMessage(1, 1, 1, "Alpha message one."),
        makeMessage(2, 2, 1, "Alpha message two."),
        makeMessage(3, 3, 2, "Beta message."),
      ],
      evidence: {
        1: [makeEvidence(1, 1, { title: "Alpha evidence" })],
        2: [makeEvidence(2, 2, { title: "Beta evidence" })],
      },
    });
    backend.gates.set("POST /projects/1/conversations/1/messages", gate.promise);
    renderScopedAssistant();
    const user = userEvent.setup();

    expect(await screen.findByRole("heading", { name: "Alpha B" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Alpha A/ }));
    expect(await screen.findByRole("heading", { name: "Alpha A" })).toBeInTheDocument();
    const composer = await screen.findByLabelText("Message");
    await user.type(composer, "Unsaved alpha note.");
    await user.click(within(screen.getByRole("article", { name: "Message 1" })).getByLabelText("Include message #1 in context"));
    await user.click(screen.getByLabelText(/Evidence #1/));
    expect(screen.getByText(/Selected: 1 message and 1 eligible evidence item/)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Save note" }));
    expect(screen.getByRole("button", { name: "Saving note…" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: /Alpha B/ }));
    expect(await screen.findByRole("heading", { name: "Alpha B" })).toBeInTheDocument();
    expect(screen.getByLabelText("Message")).toHaveValue("");
    expect(within(screen.getByRole("article", { name: "Message 2" })).getByLabelText("Include message #2 in context")).not.toBeChecked();
    expect(screen.getByLabelText(/Evidence #1/)).not.toBeChecked();
    expect(screen.getByText(/Selected: 0 messages and 0 eligible evidence items/)).toBeInTheDocument();

    await user.type(screen.getByLabelText("Message"), "Beta-safe unsaved text.");
    gate.resolve();
    await waitFor(() =>
      expect(backend.store.messages.some((message) => message.content === "Unsaved alpha note.")).toBe(true),
    );
    await waitFor(() => expect(screen.queryByRole("button", { name: "Saving note…" })).not.toBeInTheDocument());
    // The stale Alpha response must not clear or replace Alpha B's unsaved text.
    expect(backend.requests.filter((request) => request.method === "POST")).toHaveLength(1);
    expect(screen.getByLabelText("Message")).toHaveValue("Beta-safe unsaved text.");
    expect(screen.queryByText(/Saved local note/)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Go project 2 assistant" }));
    expect(await screen.findByRole("heading", { name: "Beta A" })).toBeInTheDocument();
    expect(await screen.findByRole("article", { name: "Message 3" })).toHaveTextContent("Beta message.");
    expect(screen.getByLabelText("Message")).toHaveValue("");
    expect(screen.queryByText("Alpha A")).not.toBeInTheDocument();
    expect(screen.queryByText("Alpha message one.")).not.toBeInTheDocument();
    expect(await screen.findByLabelText(/Evidence #2/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Evidence #1/)).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Go project 1 assistant" }));
    expect(await screen.findByRole("heading", { name: "Alpha B" })).toBeInTheDocument();
    expect(screen.getByLabelText("Message")).toHaveValue("");
    expect(await screen.findByRole("article", { name: "Message 2" })).toHaveTextContent("Alpha message two.");
    await user.click(screen.getByRole("button", { name: /Alpha A/ }));
    expect(await screen.findByRole("article", { name: "Message 4" })).toHaveTextContent("Unsaved alpha note.");
    expect(screen.getByLabelText("Include message #1 in context")).not.toBeChecked();
    expect(screen.getByText(/Selected: 0 messages and 0 eligible evidence items/)).toBeInTheDocument();
  });

  it("prevents duplicate in-flight conversation, message, and context writes", async () => {
    const conversationGate = deferred();
    const messageGate = deferred();
    const contextGate = deferred();
    const backend = installBackend({
      conversations: [makeConversation(1, 1, "Existing")],
      messages: [makeMessage(1, 1, 1, "Message one.")],
    });
    backend.gates.set("POST /projects/1/conversations", conversationGate.promise);
    backend.gates.set("POST /projects/1/conversations/1/messages", messageGate.promise);
    backend.gates.set("POST /projects/1/conversations/1/context-versions", contextGate.promise);
    renderAssistant();
    const user = userEvent.setup();

    expect(await screen.findByRole("heading", { name: "Existing" })).toBeInTheDocument();
    await user.type(screen.getByLabelText("New conversation title"), "Duplicate guard");
    const createButton = screen.getByRole("button", { name: "Create conversation" });
    await user.click(createButton);
    await user.click(createButton);
    expect(backend.requests.filter((request) => request.method === "POST" && request.path === "/projects/1/conversations")).toHaveLength(1);
    conversationGate.resolve();
    expect(await screen.findByRole("button", { name: /Duplicate guard/ })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Existing/ }));

    await user.type(await screen.findByLabelText("Message"), "One submit only.");
    const noteButton = screen.getByRole("button", { name: "Save note" });
    await user.click(noteButton);
    await user.click(noteButton);
    expect(
      backend.requests.filter((request) => request.method === "POST" && request.path.endsWith("/messages")),
    ).toHaveLength(1);
    messageGate.resolve();
    expect(await screen.findByRole("article", { name: "Message 2" })).toHaveTextContent("One submit only.");

    await user.click(await screen.findByLabelText("Include message #1 in context"));
    const contextButton = screen.getByRole("button", { name: "Save local context version" });
    await user.click(contextButton);
    await user.click(contextButton);
    expect(
      backend.requests.filter((request) => request.method === "POST" && request.path.endsWith("/context-versions")),
    ).toHaveLength(1);
    contextGate.resolve();
    expect(await screen.findByRole("region", { name: "Snapshot 1 detail" })).toBeInTheDocument();
  });

  it("shows loading, recoverable errors, and empty states for assistant sections", async () => {
    const backend = installBackend({
      conversations: [makeConversation(1, 1, "Recovery")],
      messages: [makeMessage(1, 1, 1, "Loaded message.")],
      evidence: { 1: [makeEvidence(1, 1)] },
      versions: [makeVersion(1, 1, 1, {
        schema_version: 1,
        project_id: 1,
        conversation_id: 1,
        messages: [{ id: 1, kind: "note", author_type: "user", content: "Loaded message." }],
        evidence: [],
      })],
    });
    backend.failures.set("GET /projects/1/conversations", { status: 503, detail: "Conversations unavailable." });
    const first = renderAssistant();
    const user = userEvent.setup();

    expect(screen.getByText("Loading conversations…")).toBeInTheDocument();
    expect(await screen.findByText("Could not load conversations. Conversations unavailable.")).toBeInTheDocument();
    backend.failures.delete("GET /projects/1/conversations");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("heading", { name: "Recovery" })).toBeInTheDocument();
    first.unmount();

    backend.failures.set("GET /projects/1/conversations/1/messages", { status: 503, detail: "Messages unavailable." });
    backend.failures.set("GET /projects/1/conversations/1/context-versions", { status: 503, detail: "Versions unavailable." });
    backend.failures.set("GET /projects/1/evidence", { status: 503, detail: "Evidence unavailable." });
    renderAssistant();
    expect(await screen.findByText("Could not load messages. Messages unavailable.")).toBeInTheDocument();
    expect(await screen.findByText("Could not load context versions. Versions unavailable.")).toBeInTheDocument();
    expect(await screen.findByText("Could not load evidence. Evidence unavailable.")).toBeInTheDocument();
    backend.failures.delete("GET /projects/1/conversations/1/messages");
    backend.failures.delete("GET /projects/1/conversations/1/context-versions");
    backend.failures.delete("GET /projects/1/evidence");
    const retryButtons = screen.getAllByRole("button", { name: "Try again" });
    for (const button of retryButtons) {
      await user.click(button);
    }
    expect(await screen.findByRole("article", { name: "Message 1" })).toBeInTheDocument();
    expect(await screen.findByRole("article", { name: "Context version 1" })).toBeInTheDocument();
    expect(await screen.findByLabelText(/Evidence #1/)).toBeInTheDocument();
  });

  it("handles snapshot detail loading errors with retry and rejects invalid project routes", async () => {
    const backend = installBackend({
      conversations: [makeConversation(1, 1, "Detail")],
      messages: [makeMessage(1, 1, 1)],
      versions: [makeVersion(1, 1, 1, {
        schema_version: 1,
        project_id: 1,
        conversation_id: 1,
        messages: [{ id: 1, kind: "note", author_type: "user", content: "Message 1" }],
        evidence: [],
      })],
    });
    backend.failures.set("GET /projects/1/conversations/1/context-versions/1", { status: 503, detail: "Snapshot unavailable." });
    renderAssistant();
    const user = userEvent.setup();

    const version = await screen.findByRole("article", { name: "Context version 1" });
    await user.click(within(version).getByRole("button", { name: "Review snapshot #1" }));
    expect(await screen.findByText("Could not load snapshot #1. Snapshot unavailable.")).toBeInTheDocument();
    backend.failures.delete("GET /projects/1/conversations/1/context-versions/1");
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByRole("region", { name: "Snapshot 1 detail" })).toBeInTheDocument();

    renderAssistant("/projects/not-a-number/assistant");
    expect(await screen.findByText("Invalid project route.")).toBeInTheDocument();
  });

  it("previews the local-only diagnosis review bridge from the frozen snapshot without sending or queueing", async () => {
    const snapshot: ContextSnapshot = {
      schema_version: 1,
      project_id: 1,
      conversation_id: 1,
      messages: [
        { id: 1, kind: "note", author_type: "user", content: "Selected note password=hunter2 stays busy." },
        { id: 2, kind: "draft", author_type: "user", content: "Selected draft token=abc123 check BUSY pin." },
      ],
      evidence: [
        { id: 1, checksum: "checksum-1" },
        { id: 2, checksum: "checksum-2" },
      ],
    };
    const backend = installBackend({
      conversations: [makeConversation(1, 1, "Review notes")],
      messages: [
        makeMessage(1, 1, 1, "Selected note password=hunter2 stays busy.", "note"),
        makeMessage(2, 1, 1, "Selected draft token=abc123 check BUSY pin.", "draft"),
      ],
      observations: [
        makeSymptom(7, 1, "Display freezes after first refresh."),
        makeObservation(8, 1, "note", "Not a symptom observation."),
      ],
      evidence: {
        1: [
          makeEvidence(1, 1, { title: "Selected photo", mime_type: "image/png" }),
          makeEvidence(2, 1, { title: "Selected log" }),
          makeEvidence(3, 1, { title: "Unselected current", include_in_ai_context: false }),
          makeEvidence(4, 1, { title: "Deleted tombstone", deleted_at: "2026-01-03T00:00:00" }),
        ],
      },
      versions: [makeVersion(1, 1, 1, snapshot)],
    });
    renderAssistant();
    const user = userEvent.setup();

    const version = await screen.findByRole("article", { name: "Context version 1" });
    await user.click(within(version).getByRole("button", { name: "Review snapshot #1" }));
    const detail = await screen.findByRole("region", { name: "Snapshot 1 detail" });
    const symptomSelect = within(detail).getByLabelText("Symptom");
    expect(within(symptomSelect).getByRole("option", { name: /Display freezes after first refresh/ })).toBeInTheDocument();
    expect(within(symptomSelect).queryByRole("option", { name: /Not a symptom observation/ })).not.toBeInTheDocument();
    expect(within(detail).getByLabelText(/Include recent serial context/)).not.toBeChecked();
    expect(within(detail).getByRole("button", { name: "Preview diagnosis review" })).toBeDisabled();

    await user.selectOptions(symptomSelect, "7");
    const previewButton = within(detail).getByRole("button", { name: "Preview diagnosis review" });
    expect(previewButton).toBeEnabled();
    await user.click(previewButton);

    const result = await within(detail).findByRole("region", {
      name: "Diagnosis review preview for snapshot 1",
    });
    const reviewRequest = backend.requests.find((request) => request.path.endsWith("/diagnosis-review"));
    expect(reviewRequest?.method).toBe("POST");
    expect(reviewRequest?.body).toEqual({ symptom_observation_id: 7, include_serial: false });

    expect(result).toHaveTextContent("Local-only preview — not provider consent");
    expect(result).toHaveTextContent("mock / mock-diagnosis-1");
    expect(result).toHaveTextContent("Not granted — not provider consent");
    expect(result).toHaveTextContent("No — preview cannot queue, approve, or send");
    expect(result).toHaveTextContent("Selected redacted review messages (2)");
    expect(result).toHaveTextContent("password=[REDACTED]");
    expect(result).toHaveTextContent("token=[REDACTED]");
    expect(result).not.toHaveTextContent("hunter2");
    expect(result).not.toHaveTextContent("abc123");
    expect(result).toHaveTextContent("Selected context evidence (2)");
    expect(result).toHaveTextContent("Selected photo");
    expect(result).toHaveTextContent("Selected log");
    expect(result).toHaveTextContent("Image metadata: 1 image file(s), 16 bytes total");
    expect(result).toHaveTextContent("Current excluded evidence (1)");
    expect(result).toHaveTextContent("Unselected current");
    expect(result).toHaveTextContent("Excluded in the evidence settings.");
    expect(result).not.toHaveTextContent("Deleted tombstone");
    expect(result).toHaveTextContent(makeDigest(501));
    expect(result).toHaveTextContent("Base diagnosis preview budget (does not include review message text)");
    expect(result).toHaveTextContent(/review message text is shown separately/i);
    expect(within(detail).queryByRole("button", { name: /send|approve/i })).not.toBeInTheDocument();
    expect(backend.requests.some((request) => request.method === "PATCH")).toBe(false);
    expect(
      backend.requests.every(
        (request) =>
          !request.path.includes("/jobs") &&
          !request.path.includes("/diagnoses") &&
          !request.path.includes("/diagnosis-jobs") &&
          !request.path.includes("provider"),
      ),
    ).toBe(true);
  });

  it("surfaces actionable 409 conflicts without dropping or re-flagging evidence and retries explicitly", async () => {
    const snapshot: ContextSnapshot = {
      schema_version: 1,
      project_id: 1,
      conversation_id: 1,
      messages: [{ id: 1, kind: "note", author_type: "user", content: "Selected note." }],
      evidence: [{ id: 1, checksum: "checksum-1" }],
    };
    const backend = installBackend({
      conversations: [makeConversation(1, 1, "Conflict review")],
      messages: [makeMessage(1, 1, 1, "Selected note.")],
      observations: [makeSymptom(2, 1, "Rail droops under load.")],
      evidence: { 1: [makeEvidence(1, 1, { title: "Selected log" })] },
      versions: [makeVersion(1, 1, 1, snapshot)],
    });
    renderAssistant();
    const user = userEvent.setup();

    const version = await screen.findByRole("article", { name: "Context version 1" });
    await user.click(within(version).getByRole("button", { name: "Review snapshot #1" }));
    const detail = await screen.findByRole("region", { name: "Snapshot 1 detail" });
    await user.selectOptions(within(detail).getByLabelText("Symptom"), "2");
    backend.failures.set("POST /projects/1/conversations/1/context-versions/1/diagnosis-review", {
      status: 409,
      detail:
        "Selected evidence #1 is no longer eligible for diagnosis (excluded in evidence settings). " +
        "Re-enable it or create a new context version; it is not silently omitted.",
    });
    await user.click(within(detail).getByRole("button", { name: "Preview diagnosis review" }));

    expect(await within(detail).findByText("Diagnosis review blocked (409 conflict)")).toBeInTheDocument();
    expect(within(detail).getByText(/not silently omitted/)).toBeInTheDocument();
    expect(within(detail).getByText(/Nothing was sent,/)).toHaveTextContent("silently omitted, or re-flagged");
    expect(within(detail).queryByRole("region", { name: /Diagnosis review preview for snapshot/ })).not.toBeInTheDocument();
    expect(within(detail).getByLabelText("Symptom")).toHaveValue("2");
    expect(backend.requests.some((request) => request.method === "PATCH")).toBe(false);
    expect(backend.store.evidence.find((item) => item.id === 1)?.include_in_ai_context).toBe(true);
    expect(
      backend.requests.every(
        (request) =>
          !request.path.includes("/jobs") &&
          !request.path.includes("/diagnoses") &&
          !request.path.includes("/diagnosis-jobs") &&
          !request.path.includes("provider"),
      ),
    ).toBe(true);

    backend.failures.delete("POST /projects/1/conversations/1/context-versions/1/diagnosis-review");
    await user.click(within(detail).getByRole("button", { name: "Try again" }));
    expect(
      await within(detail).findByRole("region", { name: "Diagnosis review preview for snapshot 1" }),
    ).toBeInTheDocument();
  });

  it("clears review results on symptom/serial/snapshot changes, ignores stale responses, and prevents duplicate requests", async () => {
    const snapshotOne: ContextSnapshot = {
      schema_version: 1,
      project_id: 1,
      conversation_id: 1,
      messages: [{ id: 1, kind: "note", author_type: "user", content: "Snapshot one selected note." }],
      evidence: [],
    };
    const snapshotTwo: ContextSnapshot = {
      schema_version: 1,
      project_id: 1,
      conversation_id: 1,
      messages: [{ id: 2, kind: "note", author_type: "user", content: "Snapshot two selected note." }],
      evidence: [],
    };
    const gate = deferred();
    const backend = installBackend({
      conversations: [makeConversation(1, 1, "Scoped review")],
      messages: [
        makeMessage(1, 1, 1, "Snapshot one selected note."),
        makeMessage(2, 1, 1, "Snapshot two selected note."),
      ],
      observations: [
        makeSymptom(1, 1, "First explicit symptom."),
        makeSymptom(2, 1, "Second explicit symptom."),
      ],
      versions: [
        makeVersion(1, 1, 1, snapshotOne),
        makeVersion(2, 1, 1, snapshotTwo),
      ],
    });
    backend.gates.set("POST /projects/1/conversations/1/context-versions/2/diagnosis-review", gate.promise);
    renderAssistant();
    const user = userEvent.setup();

    const versionTwo = await screen.findByRole("article", { name: "Context version 2" });
    await user.click(within(versionTwo).getByRole("button", { name: "Review snapshot #2" }));
    const detail = await screen.findByRole("region", { name: "Snapshot 2 detail" });
    expect(within(detail).getByLabelText("Symptom")).toHaveValue("");
    expect(within(detail).getByLabelText(/Include recent serial context/)).not.toBeChecked();

    await user.selectOptions(within(detail).getByLabelText("Symptom"), "1");
    const previewButton = within(detail).getByRole("button", { name: "Preview diagnosis review" });
    await user.click(previewButton);
    await user.click(previewButton);
    expect(
      backend.requests.filter((request) => request.path.endsWith("/diagnosis-review")),
    ).toHaveLength(1);
    expect(within(detail).getByText(/Preparing diagnosis review preview/)).toBeInTheDocument();
    gate.resolve();
    const firstResult = await within(detail).findByRole("region", {
      name: "Diagnosis review preview for snapshot 2",
    });
    expect(firstResult).toHaveTextContent("Snapshot two selected note.");

    await user.selectOptions(within(detail).getByLabelText("Symptom"), "2");
    expect(
      within(detail).queryByRole("region", { name: /Diagnosis review preview for snapshot/ }),
    ).not.toBeInTheDocument();
    await user.click(within(detail).getByRole("button", { name: "Preview diagnosis review" }));
    const secondResult = await within(detail).findByRole("region", {
      name: "Diagnosis review preview for snapshot 2",
    });
    expect(secondResult).toHaveTextContent("Snapshot two selected note.");
    expect(
      backend.requests.filter((request) => request.path.endsWith("/diagnosis-review")).at(-1)?.body,
    ).toEqual({ symptom_observation_id: 2, include_serial: false });

    const serialToggle = within(detail).getByLabelText(/Include recent serial context/);
    await user.click(serialToggle);
    expect(
      within(detail).queryByRole("region", { name: /Diagnosis review preview for snapshot/ }),
    ).not.toBeInTheDocument();
    await user.click(within(detail).getByRole("button", { name: "Preview diagnosis review" }));
    const serialResult = await within(detail).findByRole("region", {
      name: "Diagnosis review preview for snapshot 2",
    });
    expect(serialResult).toHaveTextContent("Serial context: included (1 recent line(s))");
    expect(
      backend.requests.filter((request) => request.path.endsWith("/diagnosis-review")).at(-1)?.body,
    ).toEqual({ symptom_observation_id: 2, include_serial: true });

    const versionOne = await screen.findByRole("article", { name: "Context version 1" });
    await user.click(within(versionOne).getByRole("button", { name: "Review snapshot #1" }));
    const firstDetail = await screen.findByRole("region", { name: "Snapshot 1 detail" });
    expect(
      within(firstDetail).queryByRole("region", { name: /Diagnosis review preview for snapshot/ }),
    ).not.toBeInTheDocument();
    expect(within(firstDetail).getByLabelText("Symptom")).toHaveValue("2");
    await user.click(within(firstDetail).getByRole("button", { name: "Preview diagnosis review" }));
    expect(
      await within(firstDetail).findByRole("region", { name: "Diagnosis review preview for snapshot 1" }),
    ).toHaveTextContent("Snapshot one selected note.");
    expect(screen.queryByRole("region", { name: "Diagnosis review preview for snapshot 2" })).not.toBeInTheDocument();
    expect(
      backend.requests.filter((request) => request.path.endsWith("/diagnosis-review")).at(-1)?.body,
    ).toEqual({ symptom_observation_id: 2, include_serial: true });
  });

  it("loads explicit project symptoms with recoverable observation errors", async () => {
    const snapshot: ContextSnapshot = {
      schema_version: 1,
      project_id: 1,
      conversation_id: 1,
      messages: [{ id: 1, kind: "note", author_type: "user", content: "Symptom-backed note." }],
      evidence: [],
    };
    const backend = installBackend({
      conversations: [makeConversation(1, 1, "Symptom retry")],
      messages: [makeMessage(1, 1, 1, "Symptom-backed note.")],
      observations: [makeSymptom(3, 1, "Explicit existing symptom.")],
      versions: [makeVersion(1, 1, 1, snapshot)],
    });
    backend.failures.set("GET /projects/1/observations", { status: 503, detail: "Observations unavailable." });
    renderAssistant();
    const user = userEvent.setup();

    const version = await screen.findByRole("article", { name: "Context version 1" });
    await user.click(within(version).getByRole("button", { name: "Review snapshot #1" }));
    const detail = await screen.findByRole("region", { name: "Snapshot 1 detail" });
    expect(await within(detail).findByText("Could not load project symptoms. Observations unavailable.")).toBeInTheDocument();
    expect(within(detail).getByRole("button", { name: "Preview diagnosis review" })).toBeDisabled();

    backend.failures.delete("GET /projects/1/observations");
    await user.click(within(detail).getByRole("button", { name: "Try again" }));
    expect(
      await within(detail).findByRole("option", { name: /Explicit existing symptom/ }),
    ).toBeInTheDocument();
    expect(within(detail).getByRole("button", { name: "Preview diagnosis review" })).toBeDisabled();
  });
});
