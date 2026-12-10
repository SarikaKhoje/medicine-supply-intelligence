import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ShieldCheck, Activity, ArrowLeftRight, BrainCircuit, Lock } from "lucide-react";
import { api } from "../api/client";
import { useAuth } from "../context/AuthContext";

const loginSchema = z.object({
  email: z.string().email("Enter a valid institutional email"),
  password: z.string().min(6, "Password must be at least 6 characters"),
});

const registerSchema = z.object({
  full_name: z.string().min(2, "Full name must be at least 2 characters"),
  email: z.string().email("Enter a valid institutional email"),
  password: z
    .string()
    .min(8, "Password must be at least 8 characters")
    .regex(/[A-Z]/, "Include at least one uppercase letter")
    .regex(/[a-z]/, "Include at least one lowercase letter")
    .regex(/[0-9]/, "Include at least one digit"),
  facility_id: z.coerce.number().int().positive("Select your hospital facility"),
});

type LoginFormValues = z.infer<typeof loginSchema>;
type RegisterFormValues = z.infer<typeof registerSchema>;

const DEMO_ACCOUNTS = [
  { label: "System Admin", email: "admin@medisync.ai", pass: "Admin@1234", scope: "All 6 Facilities" },
  { label: "Mumbai Director", email: "director.mumbai@medisync.ai", pass: "Hospital@1234", scope: "Metro Apex (Shortage)" },
  { label: "Pune Director", email: "director.pune@medisync.ai", pass: "Hospital@1234", scope: "Sahyadri (Surplus)" },
  { label: "Nagpur Inventory", email: "inventory.nagpur@medisync.ai", pass: "Inventory@1234", scope: "Vidarbha District" },
];

export const LoginPage: React.FC = () => {
  const { login, registerUser } = useAuth();
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [facilities, setFacilities] = useState<Array<{ id: number; code: string; name: string; city: string }>>([]);

  useEffect(() => {
    api
      .get("/api/auth/registration-options")
      .then((res) => setFacilities(res.data.facilities || []))
      .catch(() => {});
  }, []);

  const loginForm = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const regForm = useForm<RegisterFormValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { full_name: "", email: "", password: "", facility_id: 1 },
  });

  const onLoginSubmit = async (values: LoginFormValues) => {
    setErrorMsg(null);
    try {
      await login(values.email, values.password);
      navigate("/");
    } catch (err: any) {
      if (!err.response) {
        setErrorMsg("Unable to reach the backend API (CORS origin mismatch or server waking up). Please retry in a few seconds.");
      } else {
        setErrorMsg(err.response?.data?.detail || "Authentication failed. Verify credentials.");
      }
    }
  };

  const onRegisterSubmit = async (values: RegisterFormValues) => {
    setErrorMsg(null);
    try {
      await registerUser(values);
      navigate("/");
    } catch (err: any) {
      if (!err.response) {
        setErrorMsg("Unable to reach the backend API (CORS origin mismatch or server waking up). Please retry in a few seconds.");
      } else {
        setErrorMsg(err.response?.data?.detail || "Registration failed. Check details and retry.");
      }
    }
  };

  return (
    <div className="min-h-screen bg-slate-50 flex flex-col lg:flex-row">
      {/* Left Hero Panel */}
      <section aria-label="Platform Overview" className="lg:w-7/12 bg-navy-900 text-white p-8 lg:p-14 flex flex-col justify-between">
        <div>
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-teal-500 flex items-center justify-center shadow">
              <ShieldCheck className="w-6 h-6 text-white" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-xl font-bold tracking-tight">MediSync AI</h1>
              <p className="text-xs text-teal-300">Healthcare Supply Intelligence Platform</p>
            </div>
          </div>

          <div className="mt-14 max-w-xl">
            <span className="inline-block px-3 py-1 rounded-full bg-teal-500/20 border border-teal-400/30 text-teal-200 text-xs font-semibold mb-4">
              Predict Shortages. Prevent Waste. Connect Healthcare.
            </span>
            <h2 className="text-3xl lg:text-4xl font-bold leading-tight">
              AI-Powered Medicine Demand Forecasting & Smart Redistribution
            </h2>
            <p className="mt-4 text-slate-300 text-sm lg:text-base leading-relaxed">
              Unifying multi-hospital inventory visibility with chronological ML forecasting,
              SHAP explainability, FEFO expiry intelligence, and constrained MILP optimization.
            </p>
          </div>

          <div className="mt-10 grid sm:grid-cols-3 gap-4">
            <div className="p-4 rounded-xl bg-white/5 border border-white/10">
              <Activity className="w-5 h-5 text-teal-400 mb-2" aria-hidden="true" />
              <div className="text-sm font-semibold">Demand & Stockout ML</div>
              <p className="text-xs text-slate-300 mt-1">7/15/30-day forecasts with 80% uncertainty bands & recall-tuned risk alerts.</p>
            </div>
            <div className="p-4 rounded-xl bg-white/5 border border-white/10">
              <ArrowLeftRight className="w-5 h-5 text-teal-400 mb-2" aria-hidden="true" />
              <div className="text-sm font-semibold">MILP Redistribution</div>
              <p className="text-xs text-slate-300 mt-1">Constrained HiGHS solver balancing surplus, near-expiry batches, and transit cost.</p>
            </div>
            <div className="p-4 rounded-xl bg-white/5 border border-white/10">
              <BrainCircuit className="w-5 h-5 text-teal-400 mb-2" aria-hidden="true" />
              <div className="text-sm font-semibold">SHAP Explainable AI</div>
              <p className="text-xs text-slate-300 mt-1">Transparent feature attributions and What-If crisis simulations.</p>
            </div>
          </div>
        </div>

        <div className="mt-10 pt-6 border-t border-white/10 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-300">
          <span>PromptWars × Technical Community University — Hack2Skill</span>
          <span>Synthetic Hospital Network • Zero Patient PII</span>
        </div>
      </section>

      {/* Right Auth Card */}
      <main className="lg:w-5/12 flex items-center justify-center p-6 lg:p-12">
        <div className="w-full max-w-md bg-white rounded-2xl border border-slate-200 shadow-lg p-8">
          <div className="flex items-center gap-2 text-navy-900 mb-1">
            <Lock className="w-4 h-4 text-teal-700" aria-hidden="true" />
            <h3 className="text-xl font-bold">Authorized Access</h3>
          </div>
          <p className="text-xs text-slate-600 mb-4">
            Sign in or register a facility staff account backed by persistent database storage.
          </p>

          <div role="tablist" aria-label="Authentication Mode" className="grid grid-cols-2 gap-2 p-1 bg-slate-100 rounded-lg mb-5">
            <button
              id="tab-signin"
              type="button"
              role="tab"
              aria-selected={mode === "login"}
              aria-controls="panel-auth"
              onClick={() => {
                setErrorMsg(null);
                setMode("login");
              }}
              className={`py-2 rounded-md text-xs font-semibold transition-colors ${
                mode === "login" ? "bg-white text-navy-900 shadow-sm" : "text-slate-600 hover:text-navy-900"
              }`}
            >
              Sign In
            </button>
            <button
              id="tab-register"
              type="button"
              role="tab"
              aria-selected={mode === "register"}
              aria-controls="panel-auth"
              onClick={() => {
                setErrorMsg(null);
                setMode("register");
              }}
              className={`py-2 rounded-md text-xs font-semibold transition-colors ${
                mode === "register" ? "bg-white text-navy-900 shadow-sm" : "text-slate-600 hover:text-navy-900"
              }`}
            >
              Create Account
            </button>
          </div>

          {errorMsg && (
            <div role="alert" className="mb-4 p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs font-medium">
              {errorMsg}
            </div>
          )}

          <div id="panel-auth" role="tabpanel" aria-labelledby={mode === "login" ? "tab-signin" : "tab-register"}>
            {mode === "login" ? (
              <form onSubmit={loginForm.handleSubmit(onLoginSubmit)} className="space-y-4" noValidate>
                <div>
                  <label htmlFor="login-email" className="block text-xs font-semibold text-slate-700 mb-1">
                    Institutional Email
                  </label>
                  <input
                    id="login-email"
                    type="email"
                    autoComplete="email"
                    aria-invalid={!!loginForm.formState.errors.email}
                    aria-describedby={loginForm.formState.errors.email ? "login-email-error" : undefined}
                    {...loginForm.register("email")}
                    placeholder="admin@medisync.ai"
                    className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                  {loginForm.formState.errors.email && (
                    <p id="login-email-error" role="alert" className="text-xs text-rose-700 mt-1">
                      {loginForm.formState.errors.email.message}
                    </p>
                  )}
                </div>

                <div>
                  <label htmlFor="login-password" className="block text-xs font-semibold text-slate-700 mb-1">
                    Password
                  </label>
                  <input
                    id="login-password"
                    type="password"
                    autoComplete="current-password"
                    aria-invalid={!!loginForm.formState.errors.password}
                    aria-describedby={loginForm.formState.errors.password ? "login-password-error" : undefined}
                    {...loginForm.register("password")}
                    placeholder="••••••••"
                    className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
                  />
                  {loginForm.formState.errors.password && (
                    <p id="login-password-error" role="alert" className="text-xs text-rose-700 mt-1">
                      {loginForm.formState.errors.password.message}
                    </p>
                  )}
                </div>

                <button
                  type="submit"
                  disabled={loginForm.formState.isSubmitting}
                  className="w-full py-2.5 px-4 rounded-lg bg-navy-900 hover:bg-navy-800 text-white text-sm font-semibold transition-colors disabled:opacity-60"
                >
                  {loginForm.formState.isSubmitting ? "Authenticating..." : "Sign In to MediSync AI"}
                </button>
              </form>
            ) : (
              <form onSubmit={regForm.handleSubmit(onRegisterSubmit)} className="space-y-3.5" noValidate>
                <div>
                  <label htmlFor="reg-name" className="block text-xs font-semibold text-slate-700 mb-1">
                    Full Name
                  </label>
                  <input
                    id="reg-name"
                    type="text"
                    autoComplete="name"
                    {...regForm.register("full_name")}
                    placeholder="Dr. Ananya Sharma"
                    className="w-full px-3.5 py-2 rounded-lg border border-slate-300 text-sm"
                  />
                  {regForm.formState.errors.full_name && (
                    <p role="alert" className="text-xs text-rose-700 mt-1">
                      {regForm.formState.errors.full_name.message}
                    </p>
                  )}
                </div>

                <div>
                  <label htmlFor="reg-email" className="block text-xs font-semibold text-slate-700 mb-1">
                    Institutional Email
                  </label>
                  <input
                    id="reg-email"
                    type="email"
                    autoComplete="email"
                    {...regForm.register("email")}
                    placeholder="ananya@hospital.org"
                    className="w-full px-3.5 py-2 rounded-lg border border-slate-300 text-sm"
                  />
                  {regForm.formState.errors.email && (
                    <p role="alert" className="text-xs text-rose-700 mt-1">
                      {regForm.formState.errors.email.message}
                    </p>
                  )}
                </div>

                <div>
                  <label htmlFor="reg-facility" className="block text-xs font-semibold text-slate-700 mb-1">
                    Assigned Healthcare Facility
                  </label>
                  <select
                    id="reg-facility"
                    {...regForm.register("facility_id")}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 text-sm bg-white"
                  >
                    {facilities.length === 0 ? (
                      <option value={1}>Metro Apex Tertiary Hospital</option>
                    ) : (
                      facilities.map((f) => (
                        <option key={f.id} value={f.id}>
                          {f.name} ({f.city})
                        </option>
                      ))
                    )}
                  </select>
                </div>

                <div>
                  <label htmlFor="reg-password" className="block text-xs font-semibold text-slate-700 mb-1">
                    Password (8+ chars, upper/lower/digit)
                  </label>
                  <input
                    id="reg-password"
                    type="password"
                    autoComplete="new-password"
                    {...regForm.register("password")}
                    placeholder="StrongPass@123"
                    className="w-full px-3.5 py-2 rounded-lg border border-slate-300 text-sm"
                  />
                  {regForm.formState.errors.password && (
                    <p role="alert" className="text-xs text-rose-700 mt-1">
                      {regForm.formState.errors.password.message}
                    </p>
                  )}
                </div>

                <button
                  type="submit"
                  disabled={regForm.formState.isSubmitting}
                  className="w-full py-2.5 px-4 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-sm font-semibold transition-colors disabled:opacity-60"
                >
                  {regForm.formState.isSubmitting ? "Creating Account..." : "Create Staff Account"}
                </button>
              </form>
            )}
          </div>

          {mode === "login" && (
            <div className="mt-6 pt-5 border-t border-slate-200">
              <div className="text-xs font-semibold text-slate-600 uppercase tracking-wider mb-2.5">
                Competition Demo Accounts (Click to Fill)
              </div>
              <div className="grid grid-cols-2 gap-2">
                {DEMO_ACCOUNTS.map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    aria-label={`Fill demo credentials for ${acc.label}`}
                    onClick={() => {
                      loginForm.setValue("email", acc.email);
                      loginForm.setValue("password", acc.pass);
                    }}
                    className="text-left p-2.5 rounded-lg border border-slate-200 hover:border-teal-500 hover:bg-teal-50/40 transition-colors"
                  >
                    <div className="text-xs font-semibold text-navy-900">{acc.label}</div>
                    <div className="text-[11px] text-slate-600 truncate">{acc.scope}</div>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
};
