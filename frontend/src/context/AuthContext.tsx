import React, { createContext, useContext, useEffect, useState } from "react";
import { api } from "../api/client";
import { UserProfile } from "../types";

interface AuthContextValue {
  user: UserProfile | null;
  token: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserProfile | null>(() => {
    const raw = localStorage.getItem("medisync_user");
    return raw ? JSON.parse(raw) : null;
  });
  const [token, setToken] = useState<string | null>(() => localStorage.getItem("medisync_token"));
  const [loading, setLoading] = useState<boolean>(!!localStorage.getItem("medisync_token"));

  useEffect(() => {
    const verifySession = async () => {
      if (!token) {
        setLoading(false);
        return;
      }
      try {
        const res = await api.get<UserProfile>("/api/auth/me");
        setUser(res.data);
        localStorage.setItem("medisync_user", JSON.stringify(res.data));
      } catch {
        localStorage.removeItem("medisync_token");
        localStorage.removeItem("medisync_user");
        setToken(null);
        setUser(null);
      } finally {
        setLoading(false);
      }
    };
    verifySession();
  }, [token]);

  const login = async (email: string, password: string) => {
    const res = await api.post("/api/auth/login", { email, password });
    const { access_token, user: userData } = res.data;
    localStorage.setItem("medisync_token", access_token);
    localStorage.setItem("medisync_user", JSON.stringify(userData));
    setToken(access_token);
    setUser(userData);
  };

  const logout = async () => {
    try {
      await api.post("/api/auth/logout");
    } catch {
      // Proceed with local cleanup regardless
    }
    localStorage.removeItem("medisync_token");
    localStorage.removeItem("medisync_user");
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, login, logout }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
