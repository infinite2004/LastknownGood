/** TanStack Query hooks — all server state lives here. */
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { InfiniteData } from "@tanstack/react-query";
import type {
  BoardProfile, Checkpoint, Component, ContextVersion, ContextVersionSummary, Conversation, ConversationMessage,
  Diagnosis, DiagnosisContextPreview, DiagnosisReviewPreview, DiagnosisReviewRequest, Evidence, Experiment, Job,
  MessageKind, Observation, PinAssignment, Project, ProjectState, SerialConnectionState, SerialPortInfo,
  SerialSession, TimelineEvent,
} from "@shared/api";
import type {
  ArduinoInboxEntryOut, ArduinoSourceCheckOut, ArduinoBenchmarkOut, DiagnosisOutboundCandidatePreview, DiagnosisOutboundCandidateRequest, FrozenDiagnosisSubmissionRequest,
} from "@shared/generated/models";
import { del, get, patch, post, postForm } from "./client";

const keys = {
  projects: ["projects"] as const,
  project: (id: number) => ["projects", id] as const,
  state: (id: number) => ["projects", id, "state"] as const,
  timeline: (id: number) => ["projects", id, "timeline"] as const,
  boards: ["boards"] as const,
  ports: ["serial-ports"] as const,
  sessions: (id: number) => ["projects", id, "serial-sessions"] as const,
  observations: (id: number) => ["projects", id, "observations"] as const,
  evidence: (id: number) => ["projects", id, "evidence"] as const,
  diagnoses: (id: number) => ["projects", id, "diagnoses"] as const,
  experiments: (id: number) => ["projects", id, "experiments"] as const,
  checkpoints: (id: number) => ["projects", id, "checkpoints"] as const,
  conversations: (id: number) => ["projects", id, "conversations"] as const,
  messages: (id: number, conversationId: number) =>
    ["projects", id, "conversations", conversationId, "messages"] as const,
  contextVersions: (id: number, conversationId: number) =>
    ["projects", id, "conversations", conversationId, "context-versions", "list"] as const,
  contextVersion: (id: number, conversationId: number, versionId: number) =>
    ["projects", id, "conversations", conversationId, "context-versions", "detail", versionId] as const,
};

export const CONVERSATION_PAGE_SIZE = 20;
export const MESSAGE_PAGE_SIZE = 50;
export const CONTEXT_VERSION_PAGE_SIZE = 20;

interface ConversationPage { items: Conversation[]; nextCursor: number | null }
interface MessagePage { items: ConversationMessage[]; nextCursor: number | null }
interface ContextVersionPage { items: ContextVersionSummary[]; nextCursor: number | null }

function nextPageCursor<T extends { id: number }>(items: T[], pageSize: number): number | null {
  if (items.length !== pageSize) return null;
  return items[items.length - 1]?.id ?? null;
}

export function useProjects() {
  return useQuery({ queryKey: keys.projects, queryFn: () => get<Project[]>("/projects") });
}
export function useBoards() {
  return useQuery({ queryKey: keys.boards, queryFn: () => get<BoardProfile[]>("/boards"), staleTime: Infinity });
}
export function useProjectState(projectId: number) {
  return useQuery({
    queryKey: keys.state(projectId),
    queryFn: () => get<ProjectState>(`/projects/${projectId}/state`),
    refetchInterval: 5000,
  });
}
export function useTimeline(projectId: number) {
  return useQuery({ queryKey: keys.timeline(projectId), queryFn: () => get<TimelineEvent[]>(`/projects/${projectId}/timeline`), refetchInterval: 5000 });
}
export function useSerialPorts() {
  return useQuery({ queryKey: keys.ports, queryFn: () => get<SerialPortInfo[]>("/devices/serial-ports"), refetchInterval: 4000 });
}
export function useSerialSessions(projectId: number) {
  return useQuery({ queryKey: keys.sessions(projectId), queryFn: () => get<SerialSession[]>(`/projects/${projectId}/serial/sessions`) });
}
export function useSerialStatus(projectId: number) {
  return useQuery({ queryKey: ["projects", projectId, "serial-status"], queryFn: () => get<SerialConnectionState>(`/projects/${projectId}/serial/status`), refetchInterval: 1000 });
}
export function useObservations(projectId: number) {
  return useQuery({ queryKey: keys.observations(projectId), enabled: projectId > 0, queryFn: () => get<Observation[]>(`/projects/${projectId}/observations`) });
}
export function useEvidence(projectId: number) {
  return useQuery({
    queryKey: keys.evidence(projectId),
    queryFn: () => get<Evidence[]>(`/projects/${projectId}/evidence`),
    refetchInterval: (query) => query.state.data?.some((item) => item.file_path && item.extraction_status === "pending") ? 500 : false,
  });
}
export function useProjectJobs(projectId: number) {
  return useQuery({
    queryKey: ["projects", projectId, "jobs"],
    queryFn: () => get<Job[]>(`/projects/${projectId}/jobs`),
    refetchInterval: (query) => query.state.data?.some((job) => job.status === "queued" || job.status === "running") ? 500 : false,
  });
}
export function useDiagnoses(projectId: number) {
  return useQuery({ queryKey: keys.diagnoses(projectId), queryFn: () => get<Diagnosis[]>(`/projects/${projectId}/diagnoses`) });
}
export function useExperiments(projectId: number) {
  return useQuery({ queryKey: keys.experiments(projectId), enabled: projectId > 0, queryFn: () => get<Experiment[]>(`/projects/${projectId}/experiments`) });
}
export function useCheckpoints(projectId: number) {
  return useQuery({ queryKey: keys.checkpoints(projectId), queryFn: () => get<Checkpoint[]>(`/projects/${projectId}/checkpoints`) });
}

function useInvalidator(projectId?: number) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: keys.projects });
    if (projectId !== undefined) {
      void queryClient.invalidateQueries({ queryKey: ["projects", projectId] });
    }
  };
}

export function useCreateProject() {
  const invalidate = useInvalidator();
  return useMutation({
    mutationFn: (body: Partial<Project> & { name: string }) => post<Project>("/projects", body),
    onSuccess: invalidate,
  });
}
export function useUpdateProject(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    mutationFn: (body: Partial<Project> & { expected_revision?: number }) => patch<Project>(`/projects/${projectId}`, body),
    onSuccess: invalidate,
  });
}
export function useAddPin(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    mutationFn: (body: Partial<PinAssignment> & { signal_name: string; board_pin: string; expected_revision?: number }) =>
      post<PinAssignment>(`/projects/${projectId}/pins`, body),
    onSuccess: invalidate,
  });
}
export function useUpdatePin(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    mutationFn: ({ id, ...body }: Partial<PinAssignment> & { id: number }) => patch<PinAssignment>(`/pins/${id}`, body),
    onSuccess: invalidate,
  });
}
export function useDeletePin(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({ mutationFn: (id: number) => del(`/pins/${id}`), onSuccess: invalidate });
}
export function useAddComponent(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    mutationFn: (body: Partial<Component> & { type: string; expected_revision?: number }) => post<Component>(`/projects/${projectId}/components`, body),
    onSuccess: invalidate,
  });
}
export function useUpdateComponent(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({ mutationFn: ({ id, ...body }: Partial<Component> & { id: number }) => patch<Component>(`/components/${id}`, body), onSuccess: invalidate });
}
export function useDeleteComponent(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({ mutationFn: (id: number) => del(`/components/${id}`), onSuccess: invalidate });
}
export function useSerialConnect(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    mutationFn: (body: { port: string; baud_rate: number }) => post<SerialSession>(`/projects/${projectId}/serial/connect`, body),
    retry: false, onSettled: invalidate,
  });
}
export function useSerialDisconnect(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({ mutationFn: () => post(`/projects/${projectId}/serial/disconnect`), retry: false, onSettled: invalidate });
}
export function useSerialReconnect(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({ mutationFn: () => post<SerialConnectionState>(`/projects/${projectId}/serial/reconnect`), retry: false, onSettled: invalidate });
}
export function useAddObservation(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    mutationFn: (body: { type: string; content: string }) => post<Observation>(`/projects/${projectId}/observations`, body),
    onSuccess: invalidate,
  });
}
export function useUploadEvidence(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    retry: false,
    mutationFn: (form: FormData) => postForm<Evidence>(`/projects/${projectId}/evidence`, form),
    onSettled: invalidate,
  });
}
export function useArduinoInbox(projectId: number, linkedPath: string|null, enabled: boolean) {
  return useQuery({
    queryKey: ["projects",projectId,"arduino-inbox",linkedPath],
    queryFn: () => get<ArduinoInboxEntryOut[]>(`/projects/${projectId}/arduino-inbox`),
    enabled: enabled && !!linkedPath,
    retry: false,
  });
}
export function useImportArduinoError(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    retry: false,
    mutationKey: ["arduino-inbox", projectId],
    mutationFn: (digest?: string) => post<Evidence>(digest
      ? `/projects/${projectId}/arduino-inbox/${encodeURIComponent(digest)}/import`
      : `/projects/${projectId}/arduino-inbox/import-latest`),
    onSettled: invalidate,
  });
}
export function useArchiveArduinoError(projectId:number) {
  const invalidate=useInvalidator(projectId);
  return useMutation({
    retry:false,
    mutationKey:["arduino-inbox-archive",projectId],
    mutationFn:(digest:string)=>post<void>(`/projects/${projectId}/arduino-inbox/${encodeURIComponent(digest)}/archive`),
    onSettled:invalidate,
  });
}
export function useCheckArduinoSource(projectId:number) {
  return useMutation({
    retry:false,
    mutationKey:["arduino-source-check",projectId],
    mutationFn:()=>post<ArduinoSourceCheckOut>(`/projects/${projectId}/arduino-source/check`),
  });
}
export function useCompareArduinoBuilds(projectId:number) {
  return useMutation({
    retry:false,
    mutationKey:["arduino-build-benchmark",projectId],
    mutationFn:(body:{baseline_evidence_id:number,candidate_evidence_id:number})=>post<ArduinoBenchmarkOut>(`/projects/${projectId}/arduino-benchmark/compare`,body),
  });
}
export function useSaveArduinoBenchmark(projectId:number) {
  const invalidate=useInvalidator(projectId);
  return useMutation({
    retry:false,
    mutationKey:["arduino-benchmark-save",projectId],
    mutationFn:(body:{baseline_evidence_id:number,candidate_evidence_id:number,comparison_sha256:string})=>post<Evidence>(`/projects/${projectId}/arduino-benchmark/save`,body),
    onSettled:invalidate,
  });
}
export function useToggleEvidenceAi(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    retry: false,
    mutationFn: ({ id, include }: { id: number; include: boolean }) =>
      patch<Evidence>(`/evidence/${id}`, { include_in_ai_context: include }),
    onSettled: invalidate,
  });
}
export function useRequestDiagnosis(projectId: number) {
  return useMutation({
    mutationFn: (body: {
      request_id?: string;
      included_evidence_ids: number[];
      include_serial: boolean;
      preview_digest: string;
      approved_for_cloud: boolean;
    }) => post<Job>(`/projects/${projectId}/diagnosis-jobs`, body),
  });
}
export function useJob(jobId: number | null) {
  return useQuery({
    queryKey: ["jobs", jobId],
    queryFn: () => get<Job>(`/jobs/${jobId}`),
    enabled: jobId !== null,
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "queued" || status === "running" ? 300 : false;
    },
  });
}
export function useCancelJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (jobId: number) => post<Job>(`/jobs/${jobId}/cancel`),
    onSuccess: (job) => queryClient.setQueryData(["jobs", job.id], job),
  });
}
export function useRetryJob() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (jobId: number) => post<Job>(`/jobs/${jobId}/retry`),
    onSuccess: (job) => queryClient.setQueryData(["jobs", job.id], job),
  });
}
export function useDiagnosisPreview(projectId: number) {
  return useMutation({
    mutationFn: (body: { included_evidence_ids?: number[]; include_serial?: boolean }) =>
      post<DiagnosisContextPreview>(`/projects/${projectId}/diagnosis-context-preview`, body),
  });
}
export function useStartExperiment(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    retry: false,
    mutationFn: ({ id, confirmCaution }: { id: number; confirmCaution: boolean }) =>
      post<Experiment>(`/experiments/${id}/start`, { confirm_caution: confirmCaution }),
    onSettled: invalidate,
  });
}
export function useCompleteExperiment(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    retry: false,
    mutationFn: ({ id, ...body }: { id: number; outcome: string; notes?: string; hypothesis_effect: string; evidence_ids?: number[] }) =>
      post<Experiment>(`/experiments/${id}/complete`, body),
    onSettled: invalidate,
  });
}
export function useCancelExperiment(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({ retry: false, mutationFn: (id: number) => post<Experiment>(`/experiments/${id}/cancel`), onSettled: invalidate });
}
export function useCreateCheckpoint(projectId: number) {
  return useMutation({
    mutationFn: (body: { name: string; description?: string }) => post<Job>(`/projects/${projectId}/checkpoint-jobs`, body),
  });
}
export function useCompareCheckpoints() {
  return useMutation({
    mutationFn: (body: { left_checkpoint_id: number; right_checkpoint_id: number }) =>
      post<{ left: Checkpoint; right: Checkpoint; differences: Record<string, unknown> }>("/checkpoints/compare", body),
  });
}
export function useExportReport(projectId: number) {
  return useMutation({
    mutationFn: (format: "markdown" | "json" | "both") => post<Job>(`/projects/${projectId}/report-jobs`, { format }),
  });
}

export function useConversations(projectId: number) {
  return useInfiniteQuery({
    queryKey: keys.conversations(projectId),
    enabled: projectId > 0,
    initialPageParam: null as number | null,
    queryFn: async ({ pageParam }) => {
      const beforeQuery = pageParam !== null ? "&before_id=" + String(pageParam) : "";
      const items = await get<Conversation[]>(
        `/projects/${projectId}/conversations?limit=${CONVERSATION_PAGE_SIZE}${beforeQuery}`,
      );
      return { items, nextCursor: nextPageCursor(items, CONVERSATION_PAGE_SIZE) } satisfies ConversationPage;
    },
    getNextPageParam: (lastPage) => lastPage.nextCursor ?? undefined,
  });
}

export function useCreateConversation(projectId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: { title: string }) => post<Conversation>(`/projects/${projectId}/conversations`, body),
    onSuccess: (created) => {
      const key = keys.conversations(projectId);
      const existing = queryClient.getQueryData<InfiniteData<ConversationPage, number | null>>(key);
      if (!existing) {
        void queryClient.invalidateQueries({ queryKey: key });
        return;
      }
      queryClient.setQueryData<InfiniteData<ConversationPage, number | null>>(key, (old) => {
        if (!old || old.pages.length === 0) return old;
        if (old.pages.some((page) => page.items.some((item) => item.id === created.id))) return old;
        const first = old.pages[0];
        if (!first) return old;
        return {
          ...old,
          pages: [{ ...first, items: [created, ...first.items] }, ...old.pages.slice(1)],
        };
      });
    },
  });
}

export function useMessages(projectId: number, conversationId: number) {
  return useInfiniteQuery({
    queryKey: keys.messages(projectId, conversationId),
    enabled: projectId > 0 && conversationId > 0,
    initialPageParam: null as number | null,
    queryFn: async ({ pageParam }) => {
      const afterQuery = pageParam !== null ? "&after_id=" + String(pageParam) : "";
      const items = await get<ConversationMessage[]>(
        `/projects/${projectId}/conversations/${conversationId}/messages?limit=${MESSAGE_PAGE_SIZE}${afterQuery}`,
      );
      return { items, nextCursor: nextPageCursor(items, MESSAGE_PAGE_SIZE) } satisfies MessagePage;
    },
    getNextPageParam: (lastPage) => lastPage.nextCursor ?? undefined,
  });
}

export function useAppendMessage(projectId: number, conversationId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: { kind: MessageKind; content: string }) =>
      post<ConversationMessage>(`/projects/${projectId}/conversations/${conversationId}/messages`, body),
    onSuccess: (created) => {
      const key = keys.messages(projectId, conversationId);
      const existing = queryClient.getQueryData<InfiniteData<MessagePage, number | null>>(key);
      if (!existing) {
        void queryClient.invalidateQueries({ queryKey: key });
        return;
      }
      queryClient.setQueryData<InfiniteData<MessagePage, number | null>>(key, (old) => {
        if (!old || old.pages.length === 0) return old;
        if (old.pages.some((page) => page.items.some((item) => item.id === created.id))) return old;
        const pages = [...old.pages];
        const lastIndex = pages.length - 1;
        const last = pages[lastIndex];
        if (!last) return old;
        pages[lastIndex] = { ...last, items: [...last.items, created] };
        return { ...old, pages };
      });
    },
  });
}

export function useContextVersions(projectId: number, conversationId: number) {
  return useInfiniteQuery({
    queryKey: keys.contextVersions(projectId, conversationId),
    enabled: projectId > 0 && conversationId > 0,
    initialPageParam: null as number | null,
    queryFn: async ({ pageParam }) => {
      const beforeQuery = pageParam !== null ? "&before_id=" + String(pageParam) : "";
      const items = await get<ContextVersionSummary[]>(
        `/projects/${projectId}/conversations/${conversationId}/context-versions?limit=${CONTEXT_VERSION_PAGE_SIZE}${beforeQuery}`,
      );
      return {
        items,
        nextCursor: nextPageCursor(items, CONTEXT_VERSION_PAGE_SIZE),
      } satisfies ContextVersionPage;
    },
    getNextPageParam: (lastPage) => lastPage.nextCursor ?? undefined,
  });
}

export function useContextVersion(projectId: number, conversationId: number, versionId: number | null) {
  return useQuery({
    queryKey: keys.contextVersion(projectId, conversationId, versionId ?? 0),
    enabled: projectId > 0 && conversationId > 0 && versionId !== null,
    queryFn: () =>
      get<ContextVersion>(
        `/projects/${projectId}/conversations/${conversationId}/context-versions/${versionId}`,
      ),
  });
}

export function useDiagnosisReviewPreview(projectId: number, conversationId: number, versionId: number) {
  return useMutation({
    mutationFn: (body: DiagnosisReviewRequest) =>
      post<DiagnosisReviewPreview>(
        `/projects/${projectId}/conversations/${conversationId}/context-versions/${versionId}/diagnosis-review`,
        body,
      ),
  });
}

export function useFrozenDiagnosisCandidate(projectId: number, conversationId: number, versionId: number) {
  return useMutation({
    retry: false,
    mutationFn: (body: DiagnosisOutboundCandidateRequest) =>
      post<DiagnosisOutboundCandidatePreview>(
        `/projects/${projectId}/conversations/${conversationId}/context-versions/${versionId}/diagnosis-outbound-preview`,
        body,
      ),
  });
}

export function useSubmitFrozenDiagnosis(projectId: number, conversationId: number, versionId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    retry: false,
    mutationFn: (body: FrozenDiagnosisSubmissionRequest) =>
      post<Job>(
        `/projects/${projectId}/conversations/${conversationId}/context-versions/${versionId}/diagnosis-jobs`,
        body,
      ),
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: ["projects", projectId, "jobs"] });
    },
  });
}

export function useCreateContextVersion(projectId: number, conversationId: number) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: { message_ids: number[]; evidence_ids: number[] }) =>
      post<ContextVersion>(
        `/projects/${projectId}/conversations/${conversationId}/context-versions`,
        body,
      ),
    onSuccess: (created) => {
      queryClient.setQueryData(
        keys.contextVersion(projectId, conversationId, created.id),
        created,
      );
      const listKey = keys.contextVersions(projectId, conversationId);
      const existing = queryClient.getQueryData<InfiniteData<ContextVersionPage, number | null>>(listKey);
      if (!existing) {
        void queryClient.invalidateQueries({ queryKey: listKey });
        return;
      }
      queryClient.setQueryData<InfiniteData<ContextVersionPage, number | null>>(listKey, (old) => {
        if (!old || old.pages.length === 0) return old;
        if (old.pages.some((page) => page.items.some((item) => item.id === created.id))) return old;
        const first = old.pages[0];
        if (!first) return old;
        const summary: ContextVersionSummary = {
          id: created.id,
          project_id: created.project_id,
          conversation_id: created.conversation_id,
          digest: created.digest,
          created_at: created.created_at,
        };
        return {
          ...old,
          pages: [{ ...first, items: [summary, ...first.items] }, ...old.pages.slice(1)],
        };
      });
    },
  });
}
