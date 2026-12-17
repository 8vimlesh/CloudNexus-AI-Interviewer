import { useQuery, QueryClient } from "@tanstack/react-query";
export const cache = new QueryClient({
  defaultOptions: { queries: { retry: false } },
});
export const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");
const root = API_BASE + "/api/v1";
export function save(pair: { access_token: string; refresh_token: string }) {
  sessionStorage.access = pair.access_token;
  sessionStorage.refresh = pair.refresh_token;
}
export function leave() {
  sessionStorage.removeItem("access");
  sessionStorage.removeItem("refresh");
  cache.clear();
  location.replace("/login");
}
let refreshing: Promise<void> | undefined;
export async function api<T = unknown>(
  path: string,
  body?: unknown,
  method = body === undefined ? "GET" : "POST",
  retry = true,
): Promise<T> {
  const auth =
    !path.startsWith("/public/") &&
    !["/auth/login", "/auth/refresh"].includes(path);
  const access = sessionStorage.access;
  const file = body instanceof FormData;
  const res = await fetch(root + path, {
    method,
    headers: {
      ...(!file && body !== undefined
        ? { "Content-Type": "application/json" }
        : {}),
      ...(auth ? { Authorization: "Bearer " + access } : {}),
    },
    body: file ? body : JSON.stringify(body),
    cache: "no-store",
  });
  if (auth && res.status === 401 && retry) {
    if (access === sessionStorage.access) {
      refreshing ??= api<Parameters<typeof save>[0]>("/auth/refresh", {
        refresh_token: sessionStorage.refresh,
      })
        .then(save)
        .catch(leave)
        .finally(() => {
          refreshing = undefined;
        });
      await refreshing;
    }
    return api<T>(path, body, method, false);
  }
  if (!res.ok) {
    const d = (await res.json().catch(() => ({}))).detail;
    throw new Error(
      typeof d === "string" ? d : d?.[0]?.msg || d?.message || "Request failed",
    );
  }
  if (path.endsWith("/export")) return (await res.blob()) as T;
  return res.status === 204 ? (undefined as T) : res.json();
}
export function useData<T>(path: string, interval = false) {
  return useQuery({
    queryKey: [path],
    queryFn: () => api<T>(path),
    enabled: !!path,
    refetchInterval: interval ? 4000 : false,
  });
}
export type Job = {
  id: string;
  title: string;
  description: string;
  required_skills: string[];
  preferred_skills: string[];
  assessment_weights: Record<string, number>;
};
export type Person = {
  id: string;
  full_name: string;
  email: string;
  total_experience: number;
};
export type Application = {
  id: string;
  candidate_id: string;
  job_role_id: string;
  status: string;
  resume_id: string | null;
};
export type Slot = {
  id: string;
  application_id: string;
  scheduled_at: string;
  timezone: string;
  interview_status: string;
  duration_minutes: number;
  interview_type: string;
  difficulty_level: string;
};
export const label = (s: string) => s.replaceAll("_", " ");
