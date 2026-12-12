import axios from "axios";
import type {
  Account,
  Activity,
  AiText,
  ClaimDetail,
  ClaimSummary,
  Dashboard,
  ImportBatch,
  User,
} from "./types";

const TOKEN_KEY = "erisa_token";

export const api = axios.create({ baseURL: "/api" });

// Attach the bearer token to every request.
api.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY);
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Bounce to the login screen if the token is missing/expired.
api.interceptors.response.use(
  (r) => r,
  (error) => {
    if (error.response?.status === 401 && !location.hash.includes("/login")) {
      localStorage.removeItem(TOKEN_KEY);
      location.hash = "#/login";
    }
    return Promise.reject(error);
  }
);

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t: string) => localStorage.setItem(TOKEN_KEY, t),
  clear: () => localStorage.removeItem(TOKEN_KEY),
};

export async function login(email: string, password: string): Promise<{ user: User; token: string }> {
  const form = new URLSearchParams();
  form.set("username", email);
  form.set("password", password);
  const { data } = await api.post("/auth/login", form);
  return { user: data.user, token: data.access_token };
}

export const getMe = () => api.get<User>("/auth/me").then((r) => r.data);
export const getQueue = () => api.get<ClaimSummary[]>("/queue").then((r) => r.data);
export const getClaims = (params?: Record<string, string>) =>
  api.get<ClaimSummary[]>("/claims", { params }).then((r) => r.data);
export const getClaim = (id: number) => api.get<ClaimDetail>(`/claims/${id}`).then((r) => r.data);
export const getDashboard = () => api.get<Dashboard>("/dashboard").then((r) => r.data);
export const getAccounts = () => api.get<Account[]>("/meta/accounts").then((r) => r.data);
export const getStatuses = () => api.get<string[]>("/meta/statuses").then((r) => r.data);
export const getImports = () => api.get<ImportBatch[]>("/imports").then((r) => r.data);

export const logActivity = (claimId: number, body: { type: string; note: string }) =>
  api.post<Activity>(`/claims/${claimId}/activities`, body).then((r) => r.data);
export const correctActivity = (
  claimId: number,
  activityId: number,
  body: { type?: string; note: string }
) => api.put(`/claims/${claimId}/activities/${activityId}`, body).then((r) => r.data);
export const changeStatus = (claimId: number, body: { to_status: string; reason?: string }) =>
  api.post<ClaimDetail>(`/claims/${claimId}/status`, body).then((r) => r.data);
export const getClaimSummary = (claimId: number) =>
  api.post<AiText>(`/claims/${claimId}/ai-summary`).then((r) => r.data);
export const getDashboardNarrative = () =>
  api.post<AiText>("/dashboard/narrative").then((r) => r.data);

export const uploadImport = (files: Record<string, File | undefined>) => {
  const form = new FormData();
  Object.entries(files).forEach(([key, file]) => {
    if (file) form.append(key, file);
  });
  return api.post<ImportBatch>("/imports", form).then((r) => r.data);
};
