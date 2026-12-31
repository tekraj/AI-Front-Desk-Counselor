import { api } from "@/lib/api";
import type { Page, Role, RoleInfo, User, UserStatus } from "@/lib/types";

export interface UserFilters {
  search?: string;
  role?: Role | "";
  status?: UserStatus | "";
  page?: number;
  page_size?: number;
}

export interface UserInput {
  email: string;
  full_name: string;
  phone?: string | null;
  role: Role;
  status?: UserStatus;
  password?: string;
}

export const usersService = {
  list: (f: UserFilters) => api.get<Page<User>>("/users", { ...f }),
  roles: () => api.get<RoleInfo[]>("/users/roles"),
  get: (id: string) => api.get<User>(`/users/${id}`),
  create: (data: UserInput) => api.post<User>("/users", data),
  update: (id: string, data: Partial<UserInput>) => api.patch<User>(`/users/${id}`, data),
  resetPassword: (id: string, new_password: string) =>
    api.post<{ message: string }>(`/users/${id}/reset-password`, { new_password }),
  unlock: (id: string) => api.post<User>(`/users/${id}/unlock`),
  revokeSessions: (id: string) => api.post<{ message: string }>(`/users/${id}/revoke-sessions`),
};
