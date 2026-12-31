import { api, apiFetch, tokenStore } from "@/lib/api";
import type { CurrentUser, TokenResponse } from "@/lib/types";

export const authService = {
  async login(email: string, password: string): Promise<TokenResponse> {
    const data = await apiFetch<TokenResponse>("/auth/login", {
      method: "POST",
      body: { email, password },
      auth: false,
    });
    tokenStore.set(data.access_token);
    return data;
  },
  async logout(): Promise<void> {
    try {
      await api.post("/auth/logout");
    } finally {
      tokenStore.set(null);
    }
  },
  me: () => api.get<CurrentUser>("/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    api.post<{ message: string }>("/auth/change-password", { current_password, new_password }),
};
