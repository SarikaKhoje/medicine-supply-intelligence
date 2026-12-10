import axios from "axios";

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "";

let inMemoryToken: string | null = null;

export function setInMemoryAuthToken(token: string | null): void {
  inMemoryToken = token;
}

export const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 30000,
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
