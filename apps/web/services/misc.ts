import { api, apiFetch } from "@/lib/api";
import type { DashboardSummary, HealthReport, SpeechProviders, STTResult } from "@/lib/types";

export const dashboardService = {
  summary: (days = 7) => api.get<DashboardSummary>("/dashboard/summary", { days }),
  services: () => api.get<HealthReport>("/dashboard/services"),
};

export const realtimeService = {
  token: () => api.post<{ url: string; token: string; expires_in: number }>("/realtime/token"),
  subscriptionToken: (channel: string) =>
    api.post<{ channel: string; token: string }>("/realtime/subscription-token", { channel }),
};

export interface TTSInput {
  text: string;
  voice?: string;
  speed?: number;
  language?: string;
  provider?: string;
}

export const speechService = {
  providers: () => api.get<SpeechProviders>("/speech/providers"),
  async tts(input: TTSInput): Promise<{ blob: Blob; provider: string | null; voice: string | null }> {
    const res = await apiFetch<Response>("/speech/tts", { method: "POST", body: input, raw: true });
    return {
      blob: await res.blob(),
      provider: res.headers.get("x-speech-provider"),
      voice: res.headers.get("x-speech-voice"),
    };
  },
  stt(file: Blob, filename: string, language = "en", provider?: string) {
    const form = new FormData();
    form.append("file", file, filename);
    form.append("language", language);
    if (provider) form.append("provider", provider);
    return api.post<STTResult>("/speech/stt", form);
  },
};
