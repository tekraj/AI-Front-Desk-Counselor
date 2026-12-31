import { api } from "@/lib/api";
import type { ChatMessage, ChatSession, ChatStats, ChatStatus, Page } from "@/lib/types";

export interface ChatFilters {
  status?: ChatStatus | "";
  mine?: boolean;
  unassigned?: boolean;
  search?: string;
  page?: number;
  page_size?: number;
}

export const chatService = {
  sessions: (f: ChatFilters) => api.get<Page<ChatSession>>("/chat/sessions", { ...f }),
  session: (id: string) => api.get<ChatSession>(`/chat/sessions/${id}`),
  messages: (id: string, before?: string) =>
    api.get<ChatMessage[]>(`/chat/sessions/${id}/messages`, { before, limit: 100 }),
  send: (id: string, content: string) => api.post<ChatMessage>(`/chat/sessions/${id}/messages`, { content }),
  assign: (id: string, user_id?: string) => api.post<ChatSession>(`/chat/sessions/${id}/assign`, { user_id }),
  close: (id: string) => api.post<ChatSession>(`/chat/sessions/${id}/close`),
  stats: () => api.get<ChatStats>("/chat/stats"),
};
