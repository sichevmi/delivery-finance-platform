/**
 * HTTP-клиент API.
 *
 * Авторизация: access/refresh токены в localStorage, заголовок
 * `Authorization: Bearer <token>` (cookie не используются).
 * При 401 — одна попытка refresh (single-flight), повтор исходного запроса,
 * при неудаче — очистка токенов и вызов обработчика "сессия истекла".
 */

const ACCESS_KEY = "finflow_access_token";
const REFRESH_KEY = "finflow_refresh_token";

export const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";

export class ApiError extends Error {
  status: number;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.name = "ApiError";
  }
}

export const tokenStore = {
  getAccess(): string | null {
    return localStorage.getItem(ACCESS_KEY);
  },
  getRefresh(): string | null {
    return localStorage.getItem(REFRESH_KEY);
  },
  set(access: string, refresh?: string | null): void {
    localStorage.setItem(ACCESS_KEY, access);
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear(): void {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

let unauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

let refreshPromise: Promise<string | null> | null = null;

async function doRefresh(): Promise<string | null> {
  const refresh = tokenStore.getRefresh();
  if (!refresh) return null;

  try {
    const response = await fetch(`${API_BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    });
    if (!response.ok) return null;
    const data = (await response.json()) as { access_token: string; refresh_token?: string };
    tokenStore.set(data.access_token, data.refresh_token || refresh);
    return data.access_token;
  } catch {
    return null;
  }
}

/** Refresh с single-flight: параллельные 401 ждут один и тот же запрос. */
function refreshAccessToken(): Promise<string | null> {
  if (!refreshPromise) {
    refreshPromise = doRefresh().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

function extractDetail(data: unknown, status: number): string {
  if (data && typeof data === "object" && "detail" in data) {
    const detail = (data as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((item) => (item && typeof item === "object" && "msg" in item ? String(item.msg) : ""))
        .filter(Boolean)
        .join("; ");
    }
  }
  return `Ошибка запроса (${status})`;
}

export interface ApiFetchOptions {
  /** Не добавлять Authorization и не пытаться делать refresh (login/register). */
  skipAuth?: boolean;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  opts: ApiFetchOptions = {},
): Promise<T> {
  const url = path.startsWith("http") ? path : `${API_BASE}${path}`;

  const send = (token: string | null): Promise<Response> => {
    const headers = new Headers(options.headers || {});
    if (options.body && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }
    return fetch(url, { ...options, headers });
  };

  let response = await send(opts.skipAuth ? null : tokenStore.getAccess());

  if (response.status === 401 && !opts.skipAuth) {
    const newToken = await refreshAccessToken();
    if (newToken) {
      response = await send(newToken);
    }
    if (!newToken || response.status === 401) {
      tokenStore.clear();
      unauthorizedHandler?.();
      throw new ApiError(401, "Сессия истекла — войдите снова");
    }
  }

  if (response.status === 204) {
    return undefined as T;
  }

  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!response.ok) {
    throw new ApiError(response.status, extractDetail(data, response.status));
  }
  return data as T;
}
