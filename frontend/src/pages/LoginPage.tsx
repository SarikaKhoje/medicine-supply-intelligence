import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { z } from "zod";
import { ShieldCheck, Activity, ArrowLeftRight, BrainCircuit, Lock } from "lucide-react";
import { useAuth } from "../context/AuthContext";

const loginSchema = z.object({
  email: z.string().email("Enter a valid institutional email"),
  password: z.string().min(6, "Password must be at least 6 characters"),
});

type LoginFormValues = z.infer<typeof loginSchema>;

const DEMO_ACCOUNTS = [
  { label: "System Admin", email: "admin@medisync.ai", pass: "Admin@1234", scope: "All 6 Facilities" },
  { label: "Mumbai Director", email: "director.mumbai@medisync.ai", pass: "Hospital@1234", scope: "Metro Apex (Shortage)" },
  { label: "Pune Director", email: "director.pune@medisync.ai", pass: "Hospital@1234", scope: "Sahyadri (Surplus)" },
  { label: "Nagpur Inventory", email: "inventory.nagpur@medisync.ai", pass: "Inventory@1234", scope: "Vidarbha District" },
];

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<LoginFormValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = async (values: LoginFormValues) => {
    setErrorMsg(null);
    try {
      await login(values.email, values.password);
      navigate("/");
    } catch (err: any) {
      setErrorMsg(err.response?.data?.detail || "Authentication failed. Verify credentials.");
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

      {/* Right Login Card */}
      <main className="lg:w-5/12 flex items-center justify-center p-6 lg:p-12">
        <div className="w-full max-w-md bg-white rounded-2xl border border-slate-200 shadow-lg p-8">
          <div className="flex items-center gap-2 text-navy-900 mb-1">
            <Lock className="w-4 h-4 text-teal-700" aria-hidden="true" />
            <h3 className="text-xl font-bold">Authorized Access</h3>
          </div>
          <p className="text-xs text-slate-600 mb-6">
            Sign in with role-based credentials to access facility or network intelligence.
          </p>

          {errorMsg && (
            <div role="alert" className="mb-4 p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 text-xs font-medium">
              {errorMsg}
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
            <div>
              <label htmlFor="login-email" className="block text-xs font-semibold text-slate-700 mb-1">
                Institutional Email
              </label>
              <input
                id="login-email"
                type="email"
                autoComplete="email"
                aria-invalid={!!errors.email}
                aria-describedby={errors.email ? "login-email-error" : undefined}
                {...register("email")}
                placeholder="admin@medisync.ai"
                className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
              {errors.email && (
                <p id="login-email-error" role="alert" className="text-xs text-rose-700 mt-1">
                  {errors.email.message}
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
                aria-invalid={!!errors.password}
                aria-describedby={errors.password ? "login-password-error" : undefined}
                {...register("password")}
                placeholder="••••••••"
                className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 text-sm focus:outline-none focus:ring-2 focus:ring-teal-500"
              />
              {errors.password && (
                <p id="login-password-error" role="alert" className="text-xs text-rose-700 mt-1">
                  {errors.password.message}
                </p>
              )}
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="w-full py-2.5 px-4 rounded-lg bg-navy-900 hover:bg-navy-800 text-white text-sm font-semibold transition-colors disabled:opacity-60"
            >
              {isSubmitting ? "Authenticating..." : "Sign In to MediSync AI"}
            </button>
          </form>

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
                    setValue("email", acc.email);
                    setValue("password", acc.pass);
                  }}
                  className="text-left p-2.5 rounded-lg border border-slate-200 hover:border-teal-500 hover:bg-teal-50/40 transition-colors"
                >
                  <div className="text-xs font-semibold text-navy-900">{acc.label}</div>
                  <div className="text-[11px] text-slate-600 truncate">{acc.scope}</div>
                </button>
              ))}
            </div>
          </div>
        </div>
      </main>
    </div>
  );
};
