/** TanStack Query hooks — all server state lives here. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type {
  BoardProfile, Checkpoint, Component, Diagnosis, DiagnosisContextPreview, Evidence, Experiment, Job,
  Observation, PinAssignment, Project, ProjectState, SerialConnectionState, SerialPortInfo, SerialSession, TimelineEvent,
} from "@shared/api";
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
};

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
    refetchInterval: (query) => query.state.data?.some((item) => item.extraction_status === "pending") ? 500 : false,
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
    mutationFn: (body: Partial<Project>) => patch<Project>(`/projects/${projectId}`, body),
    onSuccess: invalidate,
  });
}
export function useAddPin(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    mutationFn: (body: Partial<PinAssignment> & { signal_name: string; board_pin: string }) =>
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
    mutationFn: (body: Partial<Component> & { type: string }) => post<Component>(`/projects/${projectId}/components`, body),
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
    onSuccess: invalidate,
  });
}
export function useSerialDisconnect(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({ mutationFn: () => post(`/projects/${projectId}/serial/disconnect`), onSuccess: invalidate });
}
export function useSerialReconnect(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({ mutationFn: () => post<SerialConnectionState>(`/projects/${projectId}/serial/reconnect`), onSuccess: invalidate });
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
    mutationFn: (form: FormData) => postForm<Evidence>(`/projects/${projectId}/evidence`, form),
    onSuccess: invalidate,
  });
}
export function useToggleEvidenceAi(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    mutationFn: ({ id, include }: { id: number; include: boolean }) =>
      patch<Evidence>(`/evidence/${id}`, { include_in_ai_context: include }),
    onSuccess: invalidate,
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
    mutationFn: ({ id, confirmCaution }: { id: number; confirmCaution: boolean }) =>
      post<Experiment>(`/experiments/${id}/start`, { confirm_caution: confirmCaution }),
    onSuccess: invalidate,
  });
}
export function useCompleteExperiment(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({
    mutationFn: ({ id, ...body }: { id: number; outcome: string; notes?: string; hypothesis_effect: string; evidence_ids?: number[] }) =>
      post<Experiment>(`/experiments/${id}/complete`, body),
    onSuccess: invalidate,
  });
}
export function useCancelExperiment(projectId: number) {
  const invalidate = useInvalidator(projectId);
  return useMutation({ mutationFn: (id: number) => post<Experiment>(`/experiments/${id}/cancel`), onSuccess: invalidate });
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
