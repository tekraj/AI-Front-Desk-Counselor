// Types mirroring the API gateway's Pydantic schemas.

export type Role = "admin" | "supervisor" | "operator" | "viewer";
export type UserStatus = "active" | "inactive";
export type Permission =
  | "dashboard:read" | "system:read"
  | "users:read" | "users:write"
  | "documents:read" | "documents:write" | "documents:delete"
  | "chat:read" | "chat:respond" | "chat:manage"
  | "calls:read" | "calls:make" | "calls:control" | "calls:monitor" | "calls:recordings"
  | "devices:read" | "devices:manage"
  | "speech:use";

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface UserSummary {
  id: string;
  full_name: string;
  email: string;
  role: Role;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  role: Role;
  status: UserStatus;
  last_login_at: string | null;
  last_login_ip: string | null;
  locked_until: string | null;
  created_at: string;
  updated_at: string;
}

export interface CurrentUser extends User {
  permissions: Permission[];
}

export interface RoleInfo {
  role: Role;
  description: string;
  permissions: Permission[];
  user_count: number;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: CurrentUser;
}

export type DocumentStatus = "uploading" | "uploaded" | "failed";

export interface DocumentItem {
  id: string;
  filename: string;
  original_filename: string;
  mime_type: string;
  file_extension: string;
  file_size: number;
  checksum_sha256: string | null;
  status: DocumentStatus;
  title: string | null;
  description: string | null;
  category: string | null;
  tags: string[];
  error_message: string | null;
  uploaded_by: UserSummary | null;
  created_at: string;
  updated_at: string;
}

export interface UploadConfig {
  max_upload_size_bytes: number;
  allowed_extensions: string[];
  categories: string[];
}

export interface DocumentStats {
  total: number;
  total_size_bytes: number;
  by_status: Record<string, number>;
  by_extension: Record<string, number>;
}

export type ChatStatus = "waiting" | "active" | "closed";
export type ChatSenderType = "visitor" | "staff" | "agent" | "system";
export type HandledBy = "human" | "ai";

export interface ChatSession {
  id: string;
  visitor_name: string | null;
  visitor_email: string | null;
  visitor_phone: string | null;
  source_site: string | null;
  source_url: string | null;
  language: string;
  status: ChatStatus;
  handled_by: HandledBy;
  assigned_to: UserSummary | null;
  last_message_at: string;
  last_message_preview: string | null;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  session_id: string;
  sender_type: ChatSenderType;
  sender_user_id: string | null;
  sender_name: string | null;
  content: string;
  created_at: string;
}

export interface ChatStats {
  waiting: number;
  active: number;
  closed_today: number;
  mine: number;
}

export type CallDirection = "inbound" | "outbound" | "internal";
export type CallStatus =
  | "initiated" | "ringing" | "in_progress" | "completed" | "missed"
  | "rejected" | "busy" | "no_answer" | "failed" | "cancelled";

export const ACTIVE_CALL_STATUSES: CallStatus[] = ["initiated", "ringing", "in_progress"];

export interface Call {
  id: string;
  direction: CallDirection;
  status: CallStatus;
  handled_by: HandledBy;
  caller_number: string | null;
  caller_name: string | null;
  callee_number: string | null;
  callee_name: string | null;
  operator_extension: string | null;
  trunk: string | null;
  initiated_by: UserSummary | null;
  answered_by: UserSummary | null;
  started_at: string;
  answered_at: string | null;
  ended_at: string | null;
  duration_seconds: number | null;
  hangup_cause: string | null;
  has_recording: boolean;
  agent_state: string | null;
  notes: string | null;
  created_at: string;
}

export type TranscriptSpeaker = "caller" | "callee" | "operator" | "agent" | "system";

export interface TranscriptSegment {
  id: string;
  call_id: string;
  speaker: TranscriptSpeaker;
  text: string;
  is_final: boolean;
  language: string | null;
  start_ms: number | null;
  end_ms: number | null;
  created_at: string;
}

export interface CallDetail extends Call {
  transcript: TranscriptSegment[];
}

export interface CallStats {
  active: number;
  ringing: number;
  today_total: number;
  today_inbound: number;
  today_outbound: number;
  today_missed: number;
  avg_duration_seconds: number | null;
}

export type DeviceType = "webrtc" | "softphone" | "mobile" | "gateway";

export interface SipDevice {
  id: string;
  extension: string;
  name: string;
  device_type: DeviceType;
  user: UserSummary | null;
  is_active: boolean;
  is_default_outbound: boolean;
  ring_on_inbound: boolean;
  description: string | null;
  last_synced_at: string | null;
  sync_error: string | null;
  created_at: string;
  registration: string | null;
}

export interface SipCredentials {
  device_id: string;
  extension: string;
  username: string;
  password: string;
  domain: string;
  sip_uri: string;
  ws_url: string | null;
  transport_hint: string;
  display_name: string;
  ice_servers: string[];
}

export interface TelephonyStatus {
  enabled: boolean;
  ari_connected: boolean;
  asterisk_version: string | null;
  registered_devices: number;
  total_devices: number;
  gateways: SipDevice[];
  default_outbound_gateway: string | null;
}

export interface ServiceHealth {
  name: string;
  status: "up" | "down" | "degraded" | "disabled";
  latency_ms: number | null;
  detail: string | null;
}

export interface HealthReport {
  status: "ok" | "degraded" | "down";
  version: string;
  environment: string;
  services: ServiceHealth[];
}

export interface TimeSeriesPoint {
  date: string;
  inbound: number;
  outbound: number;
  missed: number;
}

export interface DashboardSummary {
  users_total: number;
  users_active: number;
  users_by_role: Record<string, number>;
  documents_total: number;
  documents_size_bytes: number;
  documents_recent: number;
  calls_active: number;
  calls_ringing: number;
  calls_today: number;
  calls_missed_today: number;
  calls_series: TimeSeriesPoint[];
  chats_waiting: number;
  chats_active: number;
  recent_calls: Call[];
  generated_at: string;
}

export interface SpeechProviderInfo {
  name: string;
  kind: "stt" | "tts";
  local: boolean;
  available: boolean;
  languages: string[];
  voices: string[];
  detail: string | null;
  loaded: boolean;
}

export interface SpeechProviders {
  default_stt: string;
  default_tts: string;
  default_voice: string;
  stt: SpeechProviderInfo[];
  tts: SpeechProviderInfo[];
}

export interface STTResult {
  text: string;
  language: string | null;
  duration: number | null;
  provider: string;
  segments: { start: number; end: number; text: string }[];
}

/** Envelope published by the realtime relay for every domain event. */
export interface RealtimeEvent<T = unknown> {
  id: string;
  type: string;
  occurred_at: string;
  data: T;
}
