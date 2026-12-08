import type { Accident, AccidentStatus, Alert, Camera, DashboardStats, Health, Job, MlStatus, Page, RuntimeParams, Severity, User, Video } from "./types";

const BASE: string = (import.meta.env.VITE_API_URL as string | undefined) ?? "";
const KEY = "rad_token";

export const session = {
  get token(): string | null { try { return localStorage.getItem(KEY); } catch { return null; } },
  set(t: string) { try { localStorage.setItem(KEY, t); } catch { /* storage disabled */ } },
  clear() { try { localStorage.removeItem(KEY); } catch { /* ignore */ } },
};

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (session.token) headers.set("Authorization", `Bearer ${session.token}`);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  let res: Response;
  try { res = await fetch(`${BASE}${path}`, { ...init, headers }); }
  catch { throw new ApiError(0, "Cannot reach the server. Is the backend running?"); }
  if (res.status === 401 && !path.includes("/auth/login")) { session.clear(); window.dispatchEvent(new Event("auth:logout")); }
  if (!res.ok) {
    let msg = res.statusText;
    try { const j = await res.json(); msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail ?? j); } catch { /* not json */ }
    throw new ApiError(res.status, msg || `Request failed (${res.status})`);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

const qs = (o: Record<string, unknown>) => {
  const p = new URLSearchParams();
  Object.entries(o).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== "") p.set(k, String(v)); });
  const s = p.toString();
  return s ? `?${s}` : "";
};

/** URL for <img>/<video> tags, which cannot send an Authorization header. */
export const mediaUrl = (path: string) => `${BASE}${path}${path.includes("?") ? "&" : "?"}token=${encodeURIComponent(session.token ?? "")}`;

export async function downloadFile(path: string, filename: string) {
  const res = await fetch(`${BASE}${path}`, { headers: { Authorization: `Bearer ${session.token}` } });
  if (!res.ok) throw new ApiError(res.status, "Download failed");
  const url = URL.createObjectURL(await res.blob());
  const a = Object.assign(document.createElement("a"), { href: url, download: filename });
  document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(url);
}

export interface AccidentFilters {
  q?: string; severity?: Severity | ""; status?: AccidentStatus | ""; camera_id?: number | ""; job_id?: number; date_from?: string; date_to?: string;
  sort_by?: string; order?: "asc" | "desc"; page?: number; page_size?: number;
}

export const api = {
  login: (username: string, password: string) =>
    request<{ access_token: string; user: User }>("/api/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  me: () => request<User>("/api/auth/me"),
  logout: () => request<void>("/api/auth/logout", { method: "POST" }),
  users: () => request<User[]>("/api/users"),
  health: () => request<Health>("/api/health"),
  mlStatus: () => request<MlStatus>("/api/ml/status"),
  stats: () => request<DashboardStats>("/api/dashboard/stats"),
  cameras: () => request<Camera[]>("/api/cameras"),
  createCamera: (b: { name: string; location: string; source_type: "webcam" | "cctv"; source_url: string }) =>
    request<Camera>("/api/cameras", { method: "POST", body: JSON.stringify(b) }),
  deactivateCamera: (id: number) => request<void>(`/api/cameras/${id}`, { method: "DELETE" }),
  videos: (page = 1, page_size = 50) => request<Page<Video>>(`/api/videos${qs({ page, page_size })}`),
  deleteVideo: (id: number) => request<void>(`/api/videos/${id}`, { method: "DELETE" }),
  uploadVideo: (file: File, onProgress: (pct: number) => void) =>
    new Promise<Video>((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      const fd = new FormData(); fd.append("file", file);
      xhr.open("POST", `${BASE}/api/videos/upload`);
      xhr.setRequestHeader("Authorization", `Bearer ${session.token}`);
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100));
      xhr.onerror = () => reject(new ApiError(0, "Upload failed - cannot reach the server"));
      xhr.onload = () => {
        let body: any = {}; try { body = JSON.parse(xhr.responseText); } catch { /* ignore */ }
        xhr.status >= 200 && xhr.status < 300 ? resolve(body) : reject(new ApiError(xhr.status, body.detail ?? `Upload failed (${xhr.status})`));
      };
      xhr.send(fd);
    }),
  startDetection: (video_id: number, params?: Partial<RuntimeParams>) => request<Job>("/api/detection/start", { method: "POST", body: JSON.stringify({ video_id, params }) }),
  jobs: (o: { status?: string; source_type?: string; page?: number; page_size?: number } = {}) => request<Page<Job>>(`/api/detection/jobs${qs(o)}`),
  job: (id: number) => request<Job>(`/api/detection/jobs/${id}`),
  cancelJob: (id: number) => request<Job>(`/api/detection/jobs/${id}/cancel`, { method: "POST" }),
  liveJob: () => request<Job | null>("/api/detection/live"),
  startLive: (b: { camera_id?: number; source?: string }) => request<Job>("/api/detection/webcam/start", { method: "POST", body: JSON.stringify(b) }),
  stopLive: (job_id?: number) => request<Job>("/api/detection/webcam/stop", { method: "POST", body: JSON.stringify({ job_id }) }),
  accidents: (f: AccidentFilters = {}) => request<Page<Accident>>(`/api/accidents${qs(f as Record<string, unknown>)}`),
  accident: (id: number) => request<Accident>(`/api/accidents/${id}`),
  tracking: (id: number) => request<{ trajectories: Record<string, { class: string; points: { t: number; cx: number; cy: number }[] }> }>(`/api/accidents/${id}/tracking`),
  verify: (id: number, status: "verified" | "rejected", note?: string) =>
    request<Accident>(`/api/accidents/${id}/verify`, { method: "PUT", body: JSON.stringify({ status, note: note || null }) }),
  alerts: (o: { status?: string; page?: number; page_size?: number } = {}) => request<Page<Alert>>(`/api/alerts${qs(o)}`),
  runtime: () => request<RuntimeParams>("/api/settings/runtime"),
  saveRuntime: (b: Partial<RuntimeParams>) => request<RuntimeParams>("/api/settings/runtime", { method: "PUT", body: JSON.stringify(b) }),
  evaluation: () => request<Record<string, any | null>>("/api/reports/model-evaluation"),
};
