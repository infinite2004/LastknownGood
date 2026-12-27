/** Shared API types — mirrors apps/backend/app/schemas/contracts.py exactly. */

export type ProjectStatus = "setup" | "working" | "broken" | "testing" | "unknown" | "archived";
export type RiskLevel = "low" | "caution" | "blocked";
export type HypothesisStatus = "unconfirmed" | "testing" | "confirmed" | "rejected";
export type HypothesisEffect = "supports" | "contradicts" | "inconclusive";
export type WorkflowState =
  | "no_project" | "project_ready" | "observing" | "diagnosing"
  | "test_proposed" | "test_running" | "result_required" | "working" | "checkpoint_saved";

export interface BoardProfile {
  id: number; key: string; name: string;
  manufacturer: string | null; architecture: string | null;
  default_baud_rate: number; voltage_level: number | null; supported: boolean;
}

export interface Project {
  id: number; name: string; description: string | null;
  status: ProjectStatus; workflow_state: WorkflowState; revision?: number;
  board_profile_id: number | null; board_profile: BoardProfile | null;
  firmware_path: string | null; git_repository_path: string | null;
  active_serial_port: string | null; baud_rate: number | null;
  power_source: string | null; created_at: string; updated_at: string;
}

export interface Component {
  id: number; project_id: number; type: string;
  manufacturer: string | null; model: string | null;
  quantity: number; voltage: number | null; notes: string | null;
}

export interface PinAssignment {
  id: number; project_id: number; component_id: number | null;
  signal_name: string; board_pin: string; direction: string | null;
  voltage: number | null; notes: string | null; verified: boolean;
}

export interface SerialPortInfo {
  device: string; description: string | null; manufacturer: string | null;
  product: string | null; serial_number: string | null;
  vid: number | null; pid: number | null; is_fake: boolean;
}

export interface SerialSession {
  id: number; project_id: number; port: string; baud_rate: number;
  started_at: string; ended_at: string | null; status: string;
}

export type SerialConnectionStateName =
  | "disconnected" | "connecting" | "connected" | "reconnecting"
  | "permission_denied" | "port_busy" | "device_removed" | "error";

export interface SerialConnectionState {
  state: SerialConnectionStateName;
  selected_port: string | null;
  device_identity: Record<string, unknown> | null;
  baud_rate: number | null;
  active_session_id: number | null;
  last_successful_connection: string | null;
  last_error_code: string | null;
  last_error: string | null;
  recovery_action: string | null;
  acquired_lines?: number; websocket_messages_dropped?: number; persistence_failed_lines?: number; acquisition_loss?: "unknown";
  reconnect_attempt: number;
  reconnect_attempts_max: number;
  available_actions: string[];
}

export interface SerialEntry {
  id: number; session_id: number; timestamp: string; direction: string; content: string;
}

export interface Observation {
  id: number; project_id: number; type: string; content: string;
  author_type: string; related_experiment_id: number | null; created_at: string;
}

export interface Evidence {
  id: number; project_id: number; type: string; title: string;
  file_path: string | null; mime_type: string | null; checksum: string | null;
  source: string; include_in_ai_context: boolean; created_at: string;
  extracted_text: string | null; extraction_status: string;
  extraction_metadata: Record<string, unknown>;
  deleted_at?: string | null;
}

export type MessageKind = "note" | "draft";

export interface Conversation {
  id: number; project_id: number; title: string; created_at: string;
}

export interface ConversationMessage {
  id: number; project_id: number; conversation_id: number;
  kind: MessageKind; author_type: "user"; content: string; created_at: string;
}

export interface ContextVersionSummary {
  id: number; project_id: number; conversation_id: number;
  digest: string; created_at: string;
}

export interface ContextSnapshotMessage {
  id: number; kind: MessageKind; author_type: "user"; content: string;
}

export interface ContextSnapshotEvidence {
  id: number; checksum: string | null;
}

export interface ContextSnapshot {
  schema_version: number; project_id: number; conversation_id: number;
  messages: ContextSnapshotMessage[]; evidence: ContextSnapshotEvidence[];
}

export interface ContextVersion extends ContextVersionSummary {
  snapshot: ContextSnapshot;
}

export interface EvidencePreviewItem {
  id: number; title: string; mime_type: string | null; extraction_status: string;
  included: boolean; reason: string | null; truncated: boolean;
}

export interface DiagnosisContextPreview {
  mode: "offline_demo" | "anthropic_cloud" | "openai_cloud" | "gemini_cloud"; provider: string; model: string;
  transmission_required: boolean; context: Record<string, unknown>;
  included_evidence: EvidencePreviewItem[]; excluded_evidence: EvidencePreviewItem[];
  include_serial: boolean; serial_line_count: number; image_count: number; image_bytes: number; redactions_applied: number;
  estimated_characters: number; estimated_tokens: number;
  context_limit_characters: number; within_context_budget: boolean; preview_digest: string;
}

export interface DiagnosisReviewRequest {
  symptom_observation_id: number;
  include_serial?: boolean;
}

export interface DiagnosisReviewMessage {
  id: number; kind: MessageKind; author_type: "user"; content: string;
}

export interface DiagnosisReviewPreview extends DiagnosisContextPreview {
  local_only: true;
  consent_for_diagnosis: false;
  submission_allowed: false;
  context_version_id: number;
  context_version_digest: string;
  review_input_authority: "user_authored_context_only";
  review_messages: DiagnosisReviewMessage[];
  review_redactions_applied: number;
}

export interface CandidateFrozenUserContextMessage {
  id: number; kind: MessageKind; author_type: "user"; content: string;
  authority: "non_authoritative_user_evidence"; is_instruction: false;
}

export interface CandidateDiagnosticContext {
  [key: string]: unknown;
  frozen_user_context: CandidateFrozenUserContextMessage[];
  frozen_user_context_authority: "non_authoritative_user_evidence_not_instructions";
}

export interface CandidateImageManifestEntry {
  evidence_id: number; title: string;
  mime_type: "image/jpeg" | "image/png" | "image/gif";
  checksum: string; bytes: number;
}

export interface DiagnosisOutboundCandidateRequest {
  symptom_observation_id: number;
  include_serial?: boolean;
}

export interface DiagnosisOutboundCandidatePreview {
  prompt_version: string; system_prompt_sha256: string; response_schema_sha256: string;
  candidate_only: true; local_only: true; approval_granted: false;
  consent_for_diagnosis: false; submission_allowed: false; dispatch_performed: false;
  requires_explicit_submission: true;
  mode: "offline_demo" | "anthropic_cloud" | "openai_cloud" | "gemini_cloud";
  provider: string; model: string; transmission_required: boolean;
  provider_timeout_seconds: number; provider_max_retries: number;
  context: CandidateDiagnosticContext;
  included_evidence: EvidencePreviewItem[]; excluded_evidence: EvidencePreviewItem[];
  include_serial: boolean; serial_line_count: number;
  image_count: number; image_bytes: number; image_manifest: CandidateImageManifestEntry[];
  redactions_applied: number; review_redactions_applied: number;
  estimated_characters: number; estimated_tokens: number;
  context_limit_characters: number; within_context_budget: boolean;
  blocked: boolean; blocked_reason: string | null;
  context_version_id: number; context_version_digest: string;
  symptom_observation_id: number; project_revision: number;
  candidate_input_authority: "frozen_user_evidence_not_instructions";
  local_review_digest: string; candidate_approval_digest: string;
}

export interface ExpectedOutcome { outcome: string; meaning: string }

export interface Hypothesis {
  supporting_evidence_ids?: number[]; contradicting_evidence_ids?: number[]; uncertainties?: string[];
  id: number; rank: number; cause: string; confidence: number;
  status: HypothesisStatus; supporting_evidence: string[]; contradicting_evidence: string[];
}

export interface VisualPeripheral {
  name: string; model_candidate: string | null; connection: string | null;
  confidence: number; visible_evidence: string[];
}

export interface VisualInspection {
  image_evidence_ids: number[]; quality: "usable" | "limited" | "unusable" | "not_analyzed";
  board_detected: boolean; board_name: string | null; board_confidence: number;
  peripherals: VisualPeripheral[]; observed_connections: string[];
  uncertainties: string[]; retake_guidance: string[];
}

export interface Diagnosis {
  id: number; project_id: number; model_provider: string; model_name: string;
  prompt_version: string; summary: string; status: string; created_at: string;
  hypotheses: Hypothesis[]; visual_inspection: VisualInspection; missing_information: string[]; warnings: string[];
  input_context: Record<string, unknown> | null; proposed_experiment_id: number | null;
}

export interface Job {
  evidence_id?: number | null;
  id: number; kind: string; project_id: number | null;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  progress: number; result: Record<string, unknown> | null;
  error_code: string | null; error_message: string | null;
  attempts: number; max_attempts: number; cancel_requested: boolean;
  created_at: string; started_at: string | null; completed_at: string | null; updated_at: string;
}

export interface Experiment {
  action?: import("./generated/models").DiagnosticAction | null;
  prerequisites?: string[]; power_disconnected?: boolean; reversible?: boolean;
  before_state_recorded?: boolean; confirmation_acknowledged_at?: string | null;
  recorded_result?: import("./generated/models").ExperimentRecordedResult | null;
  id: number; project_id: number; diagnosis_id: number | null; hypothesis_id: number | null;
  title: string; rationale: string | null; instructions: string[]; allowed_changes: string[];
  risk_level: RiskLevel; requires_confirmation: boolean;
  expected_outcomes: ExpectedOutcome[]; status: "proposed" | "running" | "result_required" | "completed" | "cancelled";
  started_at: string | null; completed_at: string | null; cancelled_at: string | null; created_at: string;
}

export interface Checkpoint {
  id: number; project_id: number; name: string; description: string | null;
  status: string; firmware_hash: string | null; git_commit: string | null;
  created_at: string; immutable: boolean; snapshot: Record<string, unknown> | null;
  manifest: Record<string, unknown> | null;
  archive_file_sha256: string | null;
  verification_status: "passed" | "not_verified";
}

export interface TimelineEvent {
  id: number; project_id: number; event_type: string; title: string;
  description: string | null; related_entity_type: string | null;
  related_entity_id: number | null; created_at: string;
}

export interface GitState {
  is_repo: boolean; branch: string | null; commit: string | null; commit_short: string | null;
  dirty: boolean; changed_files: string[]; diff_summary: string;
}

export interface ProjectState {
  project: Project; components: Component[]; pins: PinAssignment[];
  evidence_count: number; latest_symptom: Observation | null;
  active_experiment: Experiment | null; latest_finished_experiment?: Experiment | null; latest_diagnosis: Diagnosis | null;
  diagnosis_provenance?: import("./generated/models").DiagnosisProvenance | null;
  last_checkpoint: Checkpoint | null; git: GitState | null;
  serial_connected: boolean; allowed_workflow_events: string[];
}

export interface Report { checksum?: string | null; id: number; project_id: number; format: string; file_path: string; created_at: string }

export type SerialWsMessage =
  | { type: "serial_heartbeat"; websocket_messages_dropped: number }
  | { type: "serial_line"; session_id: number; timestamp: string; content: string }
  | ({ type: "serial_status"; connected: boolean } & SerialConnectionState)
  | { type: "serial_retention"; removed_session_ids: number[]; max_sessions: number; max_bytes: number }
  | { type: "firmware_changed"; path: string; kind: string; sha256: string };
