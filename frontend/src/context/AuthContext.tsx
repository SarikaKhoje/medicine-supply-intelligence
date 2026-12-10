import React, { createContext, useContext, useEffect, useState } from "react";
import { api, setInMemoryAuthToken } from "../api/client";
import { UserProfile } from "../types";

interface AuthContextValue {
  user: UserProfile | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  registerUser: (payload: { full_name: string; email: string; password: string; facility_id: number }) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(() => {
    const raw = sessionStorage.getItem("medisync_user");
    return raw ? JSON.parse(raw) : null;
  });
  const [loading, setLoading] = useState<boolean>(!!sessionStorage.getItem("medisync_user"));

  useEffect(() => {
    const verifySession = async () => {
      if (!sessionStorage.getItem("medisync_user")) {
        setLoading(false);
        return;
      }
      try {
        const res = await api.get<UserProfile>("/api/auth/me");
        setUser(res.data);
        sessionStorage.setItem("medisync_user", JSON.stringify(res.data));
      } catch {
        setInMemoryAuthToken(null);
        sessionStorage.removeItem("medisync_user");
        setUser(null);
      } finally {
        setLoading(false);
      }
    };
    verifySession();
  }, []);

  const login = async (email: string, password: string) => {
    const res = await api.post("/api/auth/login", { email, password });
    const { access_token, user: userData } = res.data;
    setInMemoryAuthToken(access_token);
    sessionStorage.setItem("medisync_user", JSON.stringify(userData));
    setUser(userData);
  };

  const registerUser = async (payload: { full_name: string; email: string; password: string; facility_id: number }) => {
    const res = await api.post("/api/auth/register", payload);
    const { access_token, user: userData } = res.data;
    setInMemoryAuthToken(access_token);
    sessionStorage.setItem("medisync_user", JSON.stringify(userData));
    setUser(userData);
  };

  const logout = async () => {
    try {
      await api.post("/api/auth/logout");
    } catch {
      // Proceed with local cleanup regardless
    }
    setInMemoryAuthToken(null);
    sessionStorage.removeItem("medisync_user");
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, registerUser, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
