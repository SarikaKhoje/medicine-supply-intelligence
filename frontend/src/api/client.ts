import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";

let inMemoryToken: string | null = null;

export function setInMemoryAuthToken(token: string | null): void {
  inMemoryToken = token;
}

export function extractApiError(err: unknown, fallback: string): string {
  if (typeof err === "object" && err !== null && "response" in err) {
    const resp = (err as { response?: { data?: { detail?: string } } }).response;
    if (!resp) {
      return "Unable to reach the backend API (CORS origin mismatch or server waking up). Please retry in a few seconds.";
    }
    return resp.data?.detail || fallback;
  }
  if (axios.isAxiosError(err) && !err.response) {
    return "Unable to reach the backend API (CORS origin mismatch or server waking up). Please retry in a few seconds.";
  }
  return err instanceof Error && err.message ? err.message : fallback;
}

export const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 65000,
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
});

api.interceptors.request.use((config) => {
  if (inMemoryToken) {
    config.headers.Authorization = `Bearer ${inMemoryToken}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && !window.location.pathname.includes("/login")) {
      inMemoryToken = null;
      sessionStorage.removeItem("medisync_user");
      window.location.href = "/login";
    }
    return Promise.reject(error);
  }
);

export function getApiBaseUrl(): string {
  return API_BASE_URL;
}
