import { useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import type {
  ContextVersion,
  ContextVersionSummary,
  Conversation,
  ConversationMessage,
  Evidence,
  MessageKind,
} from "@shared/api";
import {
  useAppendMessage,
  useConversations,
  useContextVersion,
  useContextVersions,
  useCreateContextVersion,
  useCreateConversation,
  useEvidence,
  useMessages,
} from "../api/hooks";
import { EmptyState } from "../components/common";
import { describeError, formatTime } from "../components/format";

const MAX_TITLE_CHARS = 200;
const MAX_MESSAGE_CHARS = 8_000;
const MAX_CONTEXT_MESSAGES = 100;
const MAX_CONTEXT_EVIDENCE = 20;

interface Feedback {
  error?: string;
  notice?: string;
}

interface ComposerState {
  kind: MessageKind;
  content: string;
}

const DEFAULT_COMPOSER: ComposerState = { kind: "note", content: "" };

function userFacingError(failure: unknown): string {
  const cleaned = describeError(failure).replace(/\s+/g, " ").trim();
  return cleaned.length > 280 ? `${cleaned.slice(0, 277)}…` : cleaned || "Something unexpected happened.";
}

function uniqueById<T extends { id: number }>(items: T[]): T[] {
  const seen = new Set<number>();
  const result: T[] = [];
  for (const item of items) {
    if (seen.has(item.id)) continue;
    seen.add(item.id);
    result.push(item);
  }
  return result;
}

function isEligibleEvidence(item: Evidence, projectId: number): boolean {
  return item.project_id === projectId && !item.deleted_at && Number.isSafeInteger(item.id) && item.id > 0;
}

function parseTime(iso: string): number | null {
  const value = Date.parse(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  return Number.isNaN(value) ? null : value;
}

function sortAscending(a: { id: number }, b: { id: number }): number {
  return a.id - b.id;
}

function sortDescending(a: { id: number }, b: { id: number }): number {
  return b.id - a.id;
}

function feedbackMarkup(feedback: Feedback | undefined) {
  if (!feedback?.error && !feedback?.notice) return null;
  return (
    <div className="assistant-feedback">
      {feedback.error && (
        <p className="field-error" role="alert">
          {feedback.error}
        </p>
      )}
      {feedback.notice && (
        <p className="small assistant-notice" role="status">
          {feedback.notice}
        </p>
      )}
    </div>
  );
}

function ConversationPanel({
  conversations,
  selectedConversationId,
  loading,
  error,
  hasNextPage,
  fetchingNextPage,
  fetchNextPageError,
  newTitle,
  creating,
  createError,
  onNewTitleChange,
  onCreate,
  onSelect,
  onLoadOlder,
  onRetry,
}: {
  conversations: Conversation[];
  selectedConversationId: number | null;
  loading: boolean;
  error: string | null;
  hasNextPage: boolean;
  fetchingNextPage: boolean;
  fetchNextPageError: string | null;
  newTitle: string;
  creating: boolean;
  createError: string | null;
  onNewTitleChange: (value: string) => void;
  onCreate: (event: FormEvent<HTMLFormElement>) => void;
  onSelect: (id: number) => void;
  onLoadOlder: () => void;
  onRetry: () => void;
}) {
  return (
    <section className="assistant-panel assistant-conversations" aria-labelledby="assistant-conversations-heading">
      <div className="assistant-panel-head">
        <span className="page-eyebrow">Local project</span>
        <h2 id="assistant-conversations-heading">Conversations</h2>
      </div>

      <form className="assistant-form" onSubmit={onCreate}>
        <div className="field">
          <label htmlFor="assistant-new-conversation-title">New conversation title</label>
          <input
            id="assistant-new-conversation-title"
            type="text"
            value={newTitle}
            maxLength={MAX_TITLE_CHARS}
            placeholder="Bench notes"
            disabled={creating}
            onChange={(event) => onNewTitleChange(event.target.value)}
          />
        </div>
        {createError && (
          <p className="field-error" role="alert">
            {createError}
          </p>
        )}
        <button type="submit" className="primary" disabled={creating}>
          {creating ? "Creating…" : "Create conversation"}
        </button>
      </form>

      <div className="assistant-list-head">
        <h3>Project conversations</h3>
        <p className="small dim">Newest first. Older conversations load in pages.</p>
      </div>

      {loading && (
        <p className="small" role="status">
          Loading conversations…
        </p>
      )}

      {error && !loading && (
        <div className="callout error" role="alert">
          <p>Could not load conversations. {error}</p>
          <button type="button" onClick={onRetry}>
            Try again
          </button>
        </div>
      )}

      {!loading && !error && conversations.length === 0 && (
        <EmptyState
          title="No conversations yet."
          hint="Create a local conversation to keep notes, drafts, and frozen context snapshots for this project."
        />
      )}

      {conversations.length > 0 && (
        <ul className="assistant-conversation-list">
          {conversations.map((conversation) => {
            const selected = conversation.id === selectedConversationId;
            return (
              <li key={conversation.id}>
                <button
                  type="button"
                  className={`assistant-conversation-button ${selected ? "selected" : ""}`}
                  aria-pressed={selected}
                  onClick={() => onSelect(conversation.id)}
                >
                  <span className="assistant-conversation-title">{conversation.title}</span>
                  <span className="small dim assistant-meta" aria-hidden="true">
                    #{conversation.id} · {formatTime(conversation.created_at)}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}

      {hasNextPage && (
        <div className="assistant-pagination">
          <button type="button" disabled={fetchingNextPage} onClick={onLoadOlder}>
            {fetchingNextPage ? "Loading older conversations…" : "Load older conversations"}
          </button>
          {fetchNextPageError && (
            <p className="field-error" role="alert">
              Could not load older conversations. {fetchNextPageError}
            </p>
          )}
        </div>
      )}
    </section>
  );
}

function SnapshotDetail({
  version,
  eligibleEvidence,
  loadedMessages,
}: {
  version: ContextVersion;
  eligibleEvidence: Evidence[];
  loadedMessages: ConversationMessage[];
}) {
  const snapshot = version.snapshot;
  const snapshotMessageIds = new Set(snapshot.messages.map((message) => message.id));
  const snapshotEvidenceIds = new Set(snapshot.evidence.map((evidence) => evidence.id));
  const snapshotTime = parseTime(version.created_at);
  const unselectedEvidence = eligibleEvidence.filter((evidence) => !snapshotEvidenceIds.has(evidence.id));
  const unselectedMessages = loadedMessages.filter(
    (message) => message.project_id === version.project_id && message.conversation_id === version.conversation_id && !snapshotMessageIds.has(message.id),
  );

  return (
    <section className="assistant-panel assistant-snapshot-detail" aria-label={`Snapshot ${version.id} detail`}>
      <header className="assistant-panel-head">
        <span className="page-eyebrow">Frozen local snapshot</span>
        <h4>Snapshot #{version.id}</h4>
        <p className="small dim">
          Saved {formatTime(version.created_at)} · immutable · local-only, not provider consent
        </p>
      </header>

      <p className="callout info">
        Local-only frozen context. Saving or viewing this snapshot did not call a model or cloud provider and is not consent to send data to one.
      </p>

      <dl className="readout assistant-readout">
        <dt>Schema version</dt>
        <dd>{snapshot.schema_version}</dd>
        <dt>Project</dt>
        <dd>#{snapshot.project_id}</dd>
        <dt>Conversation</dt>
        <dd>#{snapshot.conversation_id}</dd>
        <dt>Digest (SHA-256)</dt>
        <dd>
          <code className="assistant-digest">{version.digest}</code>
        </dd>
      </dl>

      <div className="assistant-snapshot-section">
        <h5>Frozen messages ({snapshot.messages.length})</h5>
        {snapshot.messages.length === 0 ? (
          <p className="small dim">No messages in this snapshot.</p>
        ) : (
          <ol className="assistant-snapshot-list">
            {snapshot.messages.map((message) => (
              <li key={message.id} className="assistant-snapshot-message">
                <div className="row">
                  <span className="badge setup">#{message.id}</span>
                  <span className="badge">{message.kind}</span>
                  <span className="small dim">author: {message.author_type === "user" ? "user (local)" : message.author_type}</span>
                </div>
                <p className="assistant-message-content">{message.content}</p>
              </li>
            ))}
          </ol>
        )}
      </div>

      <div className="assistant-snapshot-section">
        <h5>Frozen evidence references ({snapshot.evidence.length})</h5>
        {snapshot.evidence.length === 0 ? (
          <p className="small dim">No evidence references in this snapshot.</p>
        ) : (
          <ul className="assistant-snapshot-list">
            {snapshot.evidence.map((evidence) => (
              <li key={evidence.id} className="assistant-snapshot-evidence">
                <span className="mono">Evidence #{evidence.id}</span>
                <span className="small dim mono assistant-break">
                  checksum: {evidence.checksum ?? "not recorded"}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>

      {(unselectedEvidence.length > 0 || unselectedMessages.length > 0) && (
        <div className="callout warning assistant-newer" aria-label="Current items not in this snapshot">
          <p>
            This frozen snapshot was not changed. Current project items below are not part of it; save a new
            context version to include them.
          </p>
          {unselectedEvidence.length > 0 && (
            <>
              <h5>Current eligible evidence not in this snapshot</h5>
              <ul className="assistant-snapshot-list">
                {unselectedEvidence.map((evidence) => {
                  const created = parseTime(evidence.created_at);
                  const newer = created !== null && snapshotTime !== null && created > snapshotTime;
                  return (
                    <li key={evidence.id}>
                      <span className="mono">Evidence #{evidence.id}</span> {evidence.title}{" "}
                      <span className="badge testing">{newer ? "Newer since snapshot" : "Not selected"}</span>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
          {unselectedMessages.length > 0 && (
            <>
              <h5>Loaded messages not in this snapshot</h5>
              <ul className="assistant-snapshot-list">
                {unselectedMessages.map((message) => (
                  <li key={message.id}>
                    <span className="mono">Message #{message.id}</span> · {message.kind}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}

      <div className="assistant-snapshot-section">
        <h5>Full snapshot JSON</h5>
        <pre className="context-json assistant-snapshot-json">{JSON.stringify(snapshot, null, 2)}</pre>
      </div>
    </section>
  );
}

function AssistantForProject({ projectId }: { projectId: number }) {
  const conversationsQuery = useConversations(projectId);
  const evidenceQuery = useEvidence(projectId);
  const createConversationMutation = useCreateConversation(projectId);

  const [selectedConversationId, setSelectedConversationId] = useState<number | null>(null);
  const [createdConversations, setCreatedConversations] = useState<Conversation[]>([]);
  const [newTitle, setNewTitle] = useState("");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const [composerByConversation, setComposerByConversation] = useState<Record<number, ComposerState>>({});
  const [selectedMessagesByConversation, setSelectedMessagesByConversation] = useState<Record<number, number[]>>({});
  const [selectedEvidenceByConversation, setSelectedEvidenceByConversation] = useState<Record<number, number[]>>({});
  const [selectedVersionByConversation, setSelectedVersionByConversation] = useState<Record<number, number | null>>({});
  const [messageFeedback, setMessageFeedbackMap] = useState<Record<number, Feedback>>({});
  const [contextFeedback, setContextFeedbackMap] = useState<Record<number, Feedback>>({});
  const [pendingMessages, setPendingMessages] = useState<ReadonlySet<number>>(new Set());
  const [pendingContexts, setPendingContexts] = useState<ReadonlySet<number>>(new Set());

  const conversationInFlightRef = useRef(false);
  const messageInFlightRef = useRef(new Set<number>());
  const contextInFlightRef = useRef(new Set<number>());
  const navEpochRef = useRef(0);
  const activeConversationRef = useRef<number | null>(selectedConversationId);

  useEffect(() => {
    activeConversationRef.current = selectedConversationId;
  }, [selectedConversationId]);

  const conversations = useMemo(() => {
    const serverItems = conversationsQuery.data?.pages.flatMap((page) => page.items) ?? [];
    return uniqueById([...createdConversations, ...serverItems])
      .filter((conversation) => conversation.project_id === projectId)
      .sort(sortDescending);
  }, [conversationsQuery.data, createdConversations, projectId]);

  useEffect(() => {
    if (selectedConversationId === null && conversations.length > 0) {
      setSelectedConversationId(conversations[0]?.id ?? null);
    }
  }, [conversations, selectedConversationId]);

  const activeConversation = useMemo(
    () => conversations.find((conversation) => conversation.id === selectedConversationId) ?? null,
    [conversations, selectedConversationId],
  );
  const activeConversationId = activeConversation?.id ?? 0;

  const messagesQuery = useMessages(projectId, activeConversationId);
  const appendMessageMutation = useAppendMessage(projectId, activeConversationId);
  const contextVersionsQuery = useContextVersions(projectId, activeConversationId);
  const createContextVersionMutation = useCreateContextVersion(projectId, activeConversationId);
  const selectedVersionId = activeConversation
    ? selectedVersionByConversation[activeConversation.id] ?? null
    : null;
  const contextVersionQuery = useContextVersion(projectId, activeConversationId, selectedVersionId);

  const conversationsError = conversationsQuery.error
    ? userFacingError(conversationsQuery.error)
    : null;
  const conversationsNextError = conversationsQuery.isFetchNextPageError && conversationsQuery.error
    ? userFacingError(conversationsQuery.error)
    : null;
  const evidenceError = evidenceQuery.error ? userFacingError(evidenceQuery.error) : null;

  const messages = useMemo(() => {
    const items = messagesQuery.data?.pages.flatMap((page) => page.items) ?? [];
    return uniqueById(items)
      .filter((message) => message.project_id === projectId && message.conversation_id === activeConversationId)
      .sort(sortAscending);
  }, [messagesQuery.data, projectId, activeConversationId]);

  const versions = useMemo(() => {
    const items = contextVersionsQuery.data?.pages.flatMap((page) => page.items) ?? [];
    return uniqueById(items)
      .filter((version) => version.project_id === projectId && version.conversation_id === activeConversationId)
      .sort(sortDescending);
  }, [contextVersionsQuery.data, projectId, activeConversationId]);

  const eligibleEvidence = useMemo(() => {
    const items = evidenceQuery.data ?? [];
    return uniqueById(items)
      .filter((evidence) => isEligibleEvidence(evidence, projectId))
      .sort(sortDescending);
  }, [evidenceQuery.data, projectId]);

  const eligibleEvidenceIds = useMemo(
    () => new Set(eligibleEvidence.map((evidence) => evidence.id)),
    [eligibleEvidence],
  );

  const messagesError = messagesQuery.error ? userFacingError(messagesQuery.error) : null;
  const messagesNextError = messagesQuery.isFetchNextPageError && messagesQuery.error
    ? userFacingError(messagesQuery.error)
    : null;
  const versionsError = contextVersionsQuery.error ? userFacingError(contextVersionsQuery.error) : null;
  const versionsNextError = contextVersionsQuery.isFetchNextPageError && contextVersionsQuery.error
    ? userFacingError(contextVersionsQuery.error)
    : null;
  const versionDetailError = contextVersionQuery.error ? userFacingError(contextVersionQuery.error) : null;

  const updateMessageFeedback = (conversationId: number, feedback: Feedback) => {
    setMessageFeedbackMap((current) => ({ ...current, [conversationId]: feedback }));
  };

  const updateContextFeedback = (conversationId: number, feedback: Feedback) => {
    setContextFeedbackMap((current) => ({ ...current, [conversationId]: feedback }));
  };

  const selectConversation = (conversationId: number) => {
    if (conversationId === activeConversationRef.current) return;
    navEpochRef.current += 1;
    setSelectedConversationId(conversationId);
  };

  const handleCreateConversation = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (conversationInFlightRef.current) return;
    const submittedTitle = newTitle;
    const trimmedTitle = submittedTitle.trim();
    if (!trimmedTitle) {
      setCreateError("Conversation title is required.");
      return;
    }
    if (submittedTitle.length > MAX_TITLE_CHARS) {
      setCreateError(`Conversation title must be ${MAX_TITLE_CHARS} characters or fewer.`);
      return;
    }
    conversationInFlightRef.current = true;
    setCreating(true);
    setCreateError(null);
    const navigationEpoch = navEpochRef.current;
    try {
      const created = await createConversationMutation.mutateAsync({ title: trimmedTitle });
      setCreatedConversations((current) =>
        current.some((conversation) => conversation.id === created.id) ? current : [created, ...current],
      );
      if (navEpochRef.current === navigationEpoch) {
        setSelectedConversationId(created.id);
      }
      setNewTitle((current) => (current === submittedTitle ? "" : current));
    } catch (failure) {
      setCreateError(userFacingError(failure));
    } finally {
      conversationInFlightRef.current = false;
      setCreating(false);
    }
  };

  const activeComposer = activeConversation
    ? composerByConversation[activeConversation.id] ?? DEFAULT_COMPOSER
    : DEFAULT_COMPOSER;
  const messageBusy = activeConversation ? pendingMessages.has(activeConversation.id) : false;
  const contextBusy = activeConversation ? pendingContexts.has(activeConversation.id) : false;
  const activeMessageFeedback = activeConversation ? messageFeedback[activeConversation.id] : undefined;
  const activeContextFeedback = activeConversation ? contextFeedback[activeConversation.id] : undefined;
  const selectedMessageIds = useMemo(
    () => (activeConversationId ? selectedMessagesByConversation[activeConversationId] ?? [] : []),
    [activeConversationId, selectedMessagesByConversation],
  );
  const selectedEvidenceIds = useMemo(
    () => (activeConversationId ? selectedEvidenceByConversation[activeConversationId] ?? [] : []),
    [activeConversationId, selectedEvidenceByConversation],
  );
  const selectedMessageSet = useMemo(() => new Set(selectedMessageIds), [selectedMessageIds]);
  const selectedEvidenceSet = useMemo(() => new Set(selectedEvidenceIds), [selectedEvidenceIds]);
  const selectedValidMessageIds = useMemo(
    () => messages.filter((message) => selectedMessageSet.has(message.id)).map((message) => message.id),
    [messages, selectedMessageSet],
  );
  const selectedValidEvidenceIds = useMemo(
    () => selectedEvidenceIds.filter((id) => eligibleEvidenceIds.has(id)),
    [selectedEvidenceIds, eligibleEvidenceIds],
  );

  const selectionChanged = selectedValidMessageIds.length !== selectedMessageIds.length ||
    selectedValidEvidenceIds.length !== selectedEvidenceIds.length;

  const updateComposer = (conversationId: number, patch: Partial<ComposerState>) => {
    setComposerByConversation((current) => ({
      ...current,
      [conversationId]: { ...(current[conversationId] ?? DEFAULT_COMPOSER), ...patch },
    }));
  };

  const toggleMessageSelection = (conversationId: number, messageId: number) => {
    setSelectedMessagesByConversation((current) => {
      const existing = current[conversationId] ?? [];
      const next = existing.includes(messageId)
        ? existing.filter((id) => id !== messageId)
        : [...existing, messageId];
      return { ...current, [conversationId]: next };
    });
  };

  const toggleEvidenceSelection = (conversationId: number, evidenceId: number) => {
    if (!eligibleEvidenceIds.has(evidenceId)) return;
    const existing = selectedEvidenceByConversation[conversationId] ?? [];
    if (existing.includes(evidenceId)) {
      setSelectedEvidenceByConversation((current) => ({
        ...current,
        [conversationId]: (current[conversationId] ?? []).filter((id) => id !== evidenceId),
      }));
      return;
    }
    const validExisting = existing.filter((id) => eligibleEvidenceIds.has(id));
    if (validExisting.length >= MAX_CONTEXT_EVIDENCE) {
      updateContextFeedback(conversationId, {
        error: `Select at most ${MAX_CONTEXT_EVIDENCE} evidence items for one snapshot.`,
      });
      return;
    }
    setSelectedEvidenceByConversation((current) => ({
      ...current,
      [conversationId]: [...(current[conversationId] ?? []), evidenceId],
    }));
  };

  const handleMessageSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const conversationId = activeConversationId;
    if (!conversationId) return;
    if (messageInFlightRef.current.has(conversationId)) return;
    const submittedComposer = composerByConversation[conversationId] ?? DEFAULT_COMPOSER;
    const submittedContent = submittedComposer.content;
    const submittedKind = submittedComposer.kind;
    if (!submittedContent.trim()) {
      updateMessageFeedback(conversationId, { error: "Message content cannot be blank." });
      return;
    }
    if (submittedContent.length > MAX_MESSAGE_CHARS) {
      updateMessageFeedback(conversationId, {
        error: `Message must be ${MAX_MESSAGE_CHARS} characters or fewer.`,
      });
      return;
    }
    messageInFlightRef.current.add(conversationId);
    setPendingMessages((current) => {
      const next = new Set(current);
      next.add(conversationId);
      return next;
    });
    updateMessageFeedback(conversationId, {});
    try {
      const created = await appendMessageMutation.mutateAsync({
        kind: submittedKind,
        content: submittedContent,
      });
      setComposerByConversation((current) => {
        const entry = current[conversationId] ?? DEFAULT_COMPOSER;
        if (entry.content !== submittedContent) return current;
        return {
          ...current,
          [conversationId]: { ...entry, content: "" },
        };
      });
      updateMessageFeedback(conversationId, {
        notice: `Saved local ${created.kind} #${created.id}. No AI reply was generated.`,
      });
    } catch (failure) {
      updateMessageFeedback(conversationId, { error: userFacingError(failure) });
    } finally {
      messageInFlightRef.current.delete(conversationId);
      setPendingMessages((current) => {
        if (!current.has(conversationId)) return current;
        const next = new Set(current);
        next.delete(conversationId);
        return next;
      });
    }
  };

  const handleContextSubmit = async () => {
    const conversationId = activeConversationId;
    if (!conversationId) return;
    if (contextInFlightRef.current.has(conversationId)) return;
    const submittedMessageIds = messages
      .filter(
        (message) =>
          message.project_id === projectId &&
          message.conversation_id === conversationId &&
          selectedMessageSet.has(message.id),
      )
      .map((message) => message.id);
    if (submittedMessageIds.length === 0) {
      updateContextFeedback(conversationId, {
        error: "Select at least one message from this conversation.",
      });
      return;
    }
    if (submittedMessageIds.length > MAX_CONTEXT_MESSAGES) {
      updateContextFeedback(conversationId, {
        error: `Select at most ${MAX_CONTEXT_MESSAGES} messages for one snapshot.`,
      });
      return;
    }
    const submittedEvidenceIds = selectedEvidenceIds.filter((id) => eligibleEvidenceIds.has(id));
    if (submittedMessageIds.length !== selectedMessageIds.length ||
        submittedEvidenceIds.length !== selectedEvidenceIds.length) {
      updateContextFeedback(conversationId, { error: "Selected context changed. Review and remove unavailable selections before saving." });
      return;
    }
    if (submittedEvidenceIds.length > MAX_CONTEXT_EVIDENCE) {
      updateContextFeedback(conversationId, {
        error: `Select at most ${MAX_CONTEXT_EVIDENCE} evidence items for one snapshot.`,
      });
      return;
    }
    contextInFlightRef.current.add(conversationId);
    setPendingContexts((current) => {
      const next = new Set(current);
      next.add(conversationId);
      return next;
    });
    updateContextFeedback(conversationId, {});
    try {
      const created = await createContextVersionMutation.mutateAsync({
        message_ids: submittedMessageIds,
        evidence_ids: submittedEvidenceIds,
      });
      const submittedMessageSet = new Set(submittedMessageIds);
      setSelectedMessagesByConversation((current) => {
        const existing = current[conversationId] ?? [];
        const remaining = existing.filter((id) => !submittedMessageSet.has(id));
        if (remaining.length === existing.length) return current;
        return { ...current, [conversationId]: remaining };
      });
      const submittedEvidenceSet = new Set(submittedEvidenceIds);
      setSelectedEvidenceByConversation((current) => {
        const existing = current[conversationId] ?? [];
        const remaining = existing.filter((id) => !submittedEvidenceSet.has(id));
        if (remaining.length === existing.length) return current;
        return { ...current, [conversationId]: remaining };
      });
      setSelectedVersionByConversation((current) => ({
        ...current,
        [conversationId]: created.id,
      }));
      updateContextFeedback(conversationId, {
        notice: `Saved local frozen context version #${created.id}. Nothing was sent to a model or provider.`,
      });
    } catch (failure) {
      updateContextFeedback(conversationId, { error: userFacingError(failure) });
    } finally {
      contextInFlightRef.current.delete(conversationId);
      setPendingContexts((current) => {
        if (!current.has(conversationId)) return current;
        const next = new Set(current);
        next.delete(conversationId);
        return next;
      });
    }
  };

  return (
    <main className="page assistant-page">
      <div className="page-head">
        <div>
          <span className="page-eyebrow">Local project notes and frozen context</span>
          <h1>Engineering Assistant</h1>
        </div>
        <Link className="button" to={`/projects/${projectId}`}>
          Back to workspace
        </Link>
      </div>

      <p className="callout info assistant-disclosure">
        Local-only conversation workspace. Notes and drafts are authored by you and stored in this project on this
        Mac. No AI model is called, no reply is simulated, and saving a frozen context snapshot is not provider or
        cloud consent. Diagnosis review and approval stay in the workspace.
      </p>

      <div className="assistant-layout">
        <ConversationPanel
          conversations={conversations}
          selectedConversationId={activeConversationId || null}
          loading={conversationsQuery.isLoading}
          error={conversationsError}
          hasNextPage={Boolean(conversationsQuery.hasNextPage)}
          fetchingNextPage={conversationsQuery.isFetchingNextPage}
          fetchNextPageError={conversationsNextError}
          newTitle={newTitle}
          creating={creating}
          createError={createError}
          onNewTitleChange={setNewTitle}
          onCreate={(event) => void handleCreateConversation(event)}
          onSelect={selectConversation}
          onLoadOlder={() => {
            if (!conversationsQuery.isFetchingNextPage) {
              void conversationsQuery.fetchNextPage().catch(() => undefined);
            }
          }}
          onRetry={() => void conversationsQuery.refetch()}
        />

        <div className="assistant-main">
          {!activeConversation && (
            <EmptyState
              title="No conversation selected."
              hint="Create or select a project conversation to write local notes, review evidence, and freeze immutable context snapshots."
            />
          )}

          {activeConversation && (
            <>
              <section className="assistant-panel" aria-labelledby="assistant-active-conversation-heading">
                <header className="assistant-panel-head">
                  <span className="page-eyebrow">Conversation #{activeConversation.id}</span>
                  <h2 id="assistant-active-conversation-heading">{activeConversation.title}</h2>
                  <p className="small dim">Created {formatTime(activeConversation.created_at)} · user-authored local notes and drafts only</p>
                </header>

                <div className="assistant-section-head">
                  <h3>Messages</h3>
                  <p className="small dim">Select messages explicitly to include in a frozen context version.</p>
                </div>

                {messagesQuery.isLoading && (
                  <p className="small" role="status">
                    Loading messages…
                  </p>
                )}

                {messagesQuery.isError && !messagesQuery.data && (
                  <div className="callout error" role="alert">
                    <p>Could not load messages. {messagesError}</p>
                    <button type="button" onClick={() => void messagesQuery.refetch()}>
                      Try again
                    </button>
                  </div>
                )}

                {!messagesQuery.isLoading && !messagesQuery.isError && messages.length === 0 && (
                  <EmptyState
                    title="No messages yet."
                    hint="Add a local note or draft below. Messages are append-only user text; no assistant reply is generated."
                  />
                )}

                {messages.length > 0 && (
                  <ol className="assistant-message-list">
                    {messages.map((message) => (
                      <li key={message.id} className="assistant-message">
                        <article aria-label={`Message ${message.id}`}>
                          <header className="assistant-message-head">
                            <label className="check" htmlFor={`assistant-message-${message.id}`}>
                              <input
                                id={`assistant-message-${message.id}`}
                                type="checkbox"
                                checked={selectedMessageSet.has(message.id)}
                                onChange={() => toggleMessageSelection(activeConversation.id, message.id)}
                              />
                              Include message #{message.id} in context
                            </label>
                            <div className="row">
                              <span className={`badge assistant-kind-${message.kind}`}>{message.kind}</span>
                              <time className="small dim" dateTime={message.created_at}>
                                {formatTime(message.created_at)}
                              </time>
                            </div>
                          </header>
                          <p className="assistant-message-content">{message.content}</p>
                        </article>
                      </li>
                    ))}
                  </ol>
                )}

                {messagesQuery.hasNextPage && (
                  <div className="assistant-pagination">
                    <button
                      type="button"
                      disabled={messagesQuery.isFetchingNextPage}
                      onClick={() => {
                        if (!messagesQuery.isFetchingNextPage) {
                          void messagesQuery.fetchNextPage().catch(() => undefined);
                        }
                      }}
                    >
                      {messagesQuery.isFetchingNextPage ? "Loading more messages…" : "Load more messages"}
                    </button>
                    {messagesNextError && (
                      <p className="field-error" role="alert">
                        Could not load more messages. {messagesNextError}
                      </p>
                    )}
                  </div>
                )}

                <form className="assistant-form assistant-composer" onSubmit={(event) => void handleMessageSubmit(event)}>
                  <h3>Add explicit local note or draft</h3>
                  <div className="assistant-composer-row">
                    <div className="field assistant-kind-field">
                      <label htmlFor="assistant-message-kind">Message kind</label>
                      <select
                        id="assistant-message-kind"
                        value={activeComposer.kind}
                        disabled={messageBusy}
                        onChange={(event) =>
                          updateComposer(activeConversation.id, { kind: event.target.value as MessageKind })
                        }
                      >
                        <option value="note">Note</option>
                        <option value="draft">Draft</option>
                      </select>
                    </div>
                    <div className="field assistant-content-field">
                      <label htmlFor="assistant-message-content">Message</label>
                      <textarea
                        id="assistant-message-content"
                        rows={3}
                        value={activeComposer.content}
                        maxLength={MAX_MESSAGE_CHARS}
                        placeholder="Write a local observation, question, or draft…"
                        disabled={messageBusy}
                        onChange={(event) =>
                          updateComposer(activeConversation.id, { content: event.target.value })
                        }
                      />
                    </div>
                  </div>
                  <div className="row-between assistant-form-footer">
                    <p className="small dim">
                      User-authored only. Nothing is sent to a model, and no AI reply is generated.
                    </p>
                    <button type="submit" className="primary" disabled={messageBusy}>
                      {messageBusy
                        ? activeComposer.kind === "draft"
                          ? "Saving draft…"
                          : "Saving note…"
                        : activeComposer.kind === "draft"
                          ? "Save draft"
                          : "Save note"}
                    </button>
                  </div>
                  {feedbackMarkup(activeMessageFeedback)}
                </form>
              </section>

              <section className="assistant-panel" aria-labelledby="assistant-context-heading">
                <header className="assistant-panel-head">
                  <span className="page-eyebrow">Local review · not provider consent</span>
                  <h2 id="assistant-context-heading">Frozen context review</h2>
                  <p className="small dim">
                    Select messages from this conversation and eligible evidence from this project to save an
                    immutable local snapshot with a SHA-256 digest. Evidence is eligible when it belongs to this
                    project and is not deleted; local snapshots do not require or change diagnosis cloud-inclusion
                    flags. Nothing is transmitted to a provider.
                  </p>
                </header>

                {feedbackMarkup(activeContextFeedback)}

                <div className="assistant-context-grid">
                  <fieldset className="assistant-fieldset">
                    <legend>Conversation messages</legend>
                    <p className="small dim">
                      Select at least one message from this conversation ({selectedValidMessageIds.length} selected).
                    </p>
                    {messages.length === 0 ? (
                      <p className="small dim">No loaded messages to select.</p>
                    ) : (
                      <ul className="assistant-check-list">
                        {messages.map((message) => (
                          <li key={message.id}>
                            <label className="check" htmlFor={`assistant-context-message-${message.id}`}>
                              <input
                                id={`assistant-context-message-${message.id}`}
                                type="checkbox"
                                checked={selectedMessageSet.has(message.id)}
                                onChange={() => toggleMessageSelection(activeConversation.id, message.id)}
                              />
                              <span>
                                <span className="mono">Message #{message.id}</span> · {message.kind}:{" "}
                                {message.content.length > 120 ? `${message.content.slice(0, 117)}…` : message.content}
                              </span>
                            </label>
                          </li>
                        ))}
                      </ul>
                    )}
                  </fieldset>

                  <fieldset className="assistant-fieldset">
                    <legend>Eligible project evidence</legend>
                    <p className="small dim">
                      Current, non-deleted evidence owned by this project ({selectedValidEvidenceIds.length} selected;
                      maximum {MAX_CONTEXT_EVIDENCE}).
                    </p>
                    {evidenceQuery.isLoading && (
                      <p className="small" role="status">
                        Loading evidence…
                      </p>
                    )}
                    {evidenceQuery.isError && !evidenceQuery.data && (
                      <div className="callout error" role="alert">
                        <p>Could not load evidence. {evidenceError}</p>
                        <button type="button" onClick={() => void evidenceQuery.refetch()}>
                          Try again
                        </button>
                      </div>
                    )}
                    {!evidenceQuery.isLoading && !evidenceQuery.isError && eligibleEvidence.length === 0 && (
                      <p className="small dim">
                        No eligible evidence in this project yet. Add evidence from the workspace; deleted or
                        other-project evidence cannot be selected.
                      </p>
                    )}
                    {eligibleEvidence.length > 0 && (
                      <ul className="assistant-check-list">
                        {eligibleEvidence.map((evidence) => (
                          <li key={evidence.id}>
                            <label className="check" htmlFor={`assistant-context-evidence-${evidence.id}`}>
                              <input
                                id={`assistant-context-evidence-${evidence.id}`}
                                type="checkbox"
                                checked={selectedEvidenceSet.has(evidence.id)}
                                onChange={() => toggleEvidenceSelection(activeConversation.id, evidence.id)}
                              />
                              <span>
                                <span className="mono">Evidence #{evidence.id}</span> · {evidence.title}{" "}
                                <span className="small dim">
                                  ({evidence.type}
                                  {evidence.include_in_ai_context
                                    ? ""
                                    : "; not flagged for diagnosis cloud context, still eligible locally"}
                                  )
                                </span>
                              </span>
                            </label>
                          </li>
                        ))}
                      </ul>
                    )}
                  </fieldset>
                </div>

                {selectionChanged && (
                  <div className="callout error" role="alert">
                    <p>Some selected items are no longer available. Review your selection before freezing it.</p>
                    <button type="button" onClick={() => {
                      setSelectedMessagesByConversation((current) => ({ ...current, [activeConversationId]: selectedValidMessageIds }));
                      setSelectedEvidenceByConversation((current) => ({ ...current, [activeConversationId]: selectedValidEvidenceIds }));
                    }}>Remove unavailable selections</button>
                  </div>
                )}
                <div className="row-between assistant-context-actions">
                  <p className="small dim" role="status">
                    Selected: {selectedValidMessageIds.length} message
                    {selectedValidMessageIds.length === 1 ? "" : "s"} and {selectedValidEvidenceIds.length} eligible
                    evidence item{selectedValidEvidenceIds.length === 1 ? "" : "s"}.
                  </p>
                  <button
                    type="button"
                    className="primary"
                    disabled={contextBusy || selectionChanged || selectedValidMessageIds.length === 0}
                    onClick={() => void handleContextSubmit()}
                  >
                    {contextBusy ? "Saving local context…" : "Save local context version"}
                  </button>
                </div>

                <div className="assistant-section-head assistant-history-head">
                  <h3>Frozen context versions</h3>
                  <p className="small dim">
                    Immutable local snapshots, newest first. Opening a snapshot shows its digest and full frozen
                    payload; current evidence is never added automatically.
                  </p>
                </div>

                {contextVersionsQuery.isLoading && (
                  <p className="small" role="status">
                    Loading context versions…
                  </p>
                )}

                {contextVersionsQuery.isError && !contextVersionsQuery.data && (
                  <div className="callout error" role="alert">
                    <p>Could not load context versions. {versionsError}</p>
                    <button type="button" onClick={() => void contextVersionsQuery.refetch()}>
                      Try again
                    </button>
                  </div>
                )}

                {!contextVersionsQuery.isLoading &&
                  !contextVersionsQuery.isError &&
                  versions.length === 0 && (
                    <EmptyState
                      title="No frozen context versions yet."
                      hint="Select explicit messages and eligible evidence above, then save a local immutable snapshot."
                    />
                  )}

                {versions.length > 0 && (
                  <ul className="assistant-version-list">
                    {versions.map((version: ContextVersionSummary) => {
                      const selected = version.id === selectedVersionId;
                      return (
                        <li key={version.id}>
                          <article className="assistant-version" aria-label={`Context version ${version.id}`}>
                            <header className="assistant-version-head">
                              <div>
                                <strong className="mono">Version #{version.id}</strong>
                                <p className="small dim">{formatTime(version.created_at)} · local immutable snapshot</p>
                              </div>
                              <button
                                type="button"
                                aria-pressed={selected}
                                aria-label={`Review snapshot #${version.id}`}
                                onClick={() =>
                                  setSelectedVersionByConversation((current) => ({
                                    ...current,
                                    [activeConversation.id]: version.id,
                                  }))
                                }
                              >
                                Review snapshot
                              </button>
                            </header>
                            <p className="small dim assistant-digest-line">
                              <span className="mono">Digest:</span>{" "}
                              <code className="assistant-digest">{version.digest}</code>
                            </p>
                          </article>
                        </li>
                      );
                    })}
                  </ul>
                )}

                {contextVersionsQuery.hasNextPage && (
                  <div className="assistant-pagination">
                    <button
                      type="button"
                      disabled={contextVersionsQuery.isFetchingNextPage}
                      onClick={() => {
                        if (!contextVersionsQuery.isFetchingNextPage) {
                          void contextVersionsQuery.fetchNextPage().catch(() => undefined);
                        }
                      }}
                    >
                      {contextVersionsQuery.isFetchingNextPage
                        ? "Loading older context versions…"
                        : "Load older context versions"}
                    </button>
                    {versionsNextError && (
                      <p className="field-error" role="alert">
                        Could not load older context versions. {versionsNextError}
                      </p>
                    )}
                  </div>
                )}

                {selectedVersionId !== null && (
                  <>
                    {contextVersionQuery.isLoading && (
                      <p className="small" role="status">
                        Loading snapshot #{selectedVersionId}…
                      </p>
                    )}
                    {contextVersionQuery.isError && (
                      <div className="callout error" role="alert">
                        <p>Could not load snapshot #{selectedVersionId}. {versionDetailError}</p>
                        <button type="button" onClick={() => void contextVersionQuery.refetch()}>
                          Try again
                        </button>
                      </div>
                    )}
                    {contextVersionQuery.data && (
                      <SnapshotDetail
                        version={contextVersionQuery.data}
                        eligibleEvidence={eligibleEvidence}
                        loadedMessages={messages}
                      />
                    )}
                  </>
                )}
              </section>
            </>
          )}
        </div>
      </div>
    </main>
  );
}

export function EngineeringAssistant() {
  const params = useParams();
  const projectId = Number(params.projectId);
  if (!Number.isSafeInteger(projectId) || projectId <= 0) {
    return (
      <main className="page">
        <div className="callout error" role="alert">
          <p>Invalid project route.</p>
          <Link to="/">Back to projects</Link>
        </div>
      </main>
    );
  }
  return <AssistantForProject key={projectId} projectId={projectId} />;
}
