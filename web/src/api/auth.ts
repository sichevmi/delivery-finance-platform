import { apiFetch } from "./client";

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface UserInfo {
  id: number;
  email: string;
  role?: string;
  is_active?: boolean;
}

export function register(email: string, password: string): Promise<UserInfo> {
  return apiFetch<UserInfo>(
    "/auth/register",
    { method: "POST", body: JSON.stringify({ email, password }) },
    { skipAuth: true },
  );
}

export function login(email: string, password: string): Promise<TokenResponse> {
  return apiFetch<TokenResponse>(
    "/auth/login",
    { method: "POST", body: JSON.stringify({ email, password }) },
    { skipAuth: true },
  );
}

export function logout(refreshToken: string): Promise<{ message: string }> {
  return apiFetch<{ message: string }>("/auth/logout", {
    method: "POST",
    body: JSON.stringify({ refresh_token: refreshToken }),
  });
}

export function hello(): Promise<{ message: string; user: UserInfo }> {
  return apiFetch<{ message: string; user: UserInfo }>("/auth/hello");
}
