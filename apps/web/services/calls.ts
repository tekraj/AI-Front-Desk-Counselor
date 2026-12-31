import { api, apiFetch } from "@/lib/api";
import type {
  Call, CallDetail, CallDirection, CallStats, CallStatus, HandledBy, Page,
  SipCredentials, SipDevice, TelephonyStatus, TranscriptSegment, DeviceType,
} from "@/lib/types";

export interface CallFilters {
  direction?: CallDirection | "";
  status?: CallStatus | "";
  handled_by?: HandledBy | "";
  search?: string;
  page?: number;
  page_size?: number;
}

export const callsService = {
  list: (f: CallFilters) => api.get<Page<Call>>("/calls", { ...f }),
  active: (handled_by?: HandledBy) => api.get<Call[]>("/calls/active", { handled_by }),
  stats: () => api.get<CallStats>("/calls/stats"),
  get: (id: string) => api.get<CallDetail>(`/calls/${id}`),
  transcript: (id: string) => api.get<TranscriptSegment[]>(`/calls/${id}/transcript`),
  outbound: (destination: string, device_id?: string) =>
    api.post<Call>("/calls/outbound", { destination, device_id }),
  hangup: (id: string) => api.post(`/calls/${id}/hangup`),
  reject: (id: string) => api.post<Call>(`/calls/${id}/reject`),
  monitor: (id: string, device_id?: string) =>
    apiFetch<{ monitor_channel_id: string; extension: string }>(`/calls/${id}/monitor`, {
      method: "POST",
      query: { device_id },
    }),
  stopMonitor: (channelId: string) => api.delete(`/calls/monitor/${channelId}`),
  updateNotes: (id: string, notes: string | null) => api.patch<Call>(`/calls/${id}`, { notes }),
  async recordingUrl(id: string): Promise<string> {
    const res = await apiFetch<Response>(`/calls/${id}/recording`, { raw: true });
    return URL.createObjectURL(await res.blob());
  },
};

export interface DeviceInput {
  name: string;
  device_type: DeviceType;
  user_id?: string | null;
  extension?: string | null;
  is_default_outbound?: boolean;
  ring_on_inbound?: boolean;
  description?: string | null;
}

export const telephonyService = {
  softphone: () => api.get<SipCredentials>("/telephony/softphone"),
  status: () => api.get<TelephonyStatus>("/telephony/status"),
  devices: (device_type?: DeviceType) => api.get<SipDevice[]>("/telephony/devices", { device_type }),
  myDevices: () => api.get<SipDevice[]>("/telephony/devices/mine"),
  createDevice: (data: DeviceInput) => api.post<SipDevice>("/telephony/devices", data),
  updateDevice: (id: string, data: Partial<DeviceInput> & { is_active?: boolean }) =>
    api.patch<SipDevice>(`/telephony/devices/${id}`, data),
  deleteDevice: (id: string) => api.delete(`/telephony/devices/${id}`),
  credentials: (id: string) => api.get<SipCredentials>(`/telephony/devices/${id}/credentials`),
  rotateSecret: (id: string) => api.post<SipDevice>(`/telephony/devices/${id}/rotate-secret`),
  sync: () => api.post<{ message: string }>("/telephony/devices/sync"),
};
