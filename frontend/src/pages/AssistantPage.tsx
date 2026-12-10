import React, { useState } from "react";
import { Bot, Send } from "lucide-react";
import { api, extractApiError } from "../api/client";
import { AssistantRecord } from "../types";

const SAMPLE_QUESTIONS = [
  "Which medicines may run out in the next 7 days?",
  "Why is Metro Apex at critical risk for Meropenem?",
  "Which medicines are likely to expire soon?",
  "Which redistribution action is best right now?",
  "How much medicine should we procure?",
  "What happens if demand increases by 50% and supplier delivery is delayed?",
];

interface ChatTurn {
  role: "user" | "assistant";
  text: string;
  intent?: string;
  source?: string;
  records?: AssistantRecord[];
}

export const AssistantPage: React.FC = () => {
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const [turns, setTurns] = useState<ChatTurn[]>([
    {
      role: "assistant",
      text: "Hello! I am the MediSync Grounded Decision Assistant. Ask about stockout alerts, near-expiry batches, SHAP risk drivers, MILP transfer proposals, procurement needs, or disruption simulations.",
      source: "Live SQLAlchemy DB + Trained ML Models + SHAP + HiGHS MILP",
    },
  ]);

  const ask = async (qText: string) => {
    if (!qText.trim()) return;
    setTurns((prev) => [...prev, { role: "user", text: qText }]);
    setQuestion("");
    setLoading(true);
    try {
      const res = await api.post("/api/assistant/query", { question: qText });
      setTurns((prev) => [
        ...prev,
        {
          role: "assistant",
          text: res.data.answer,
          intent: res.data.intent,
          source: res.data.grounded_source,
          records: res.data.supporting_records,
        },
      ]);
    } catch (err: unknown) {
      setTurns((prev) => [
        ...prev,
        { role: "assistant", text: extractApiError(err, "Unable to process grounded query.") },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-navy-900">AI Decision Assistant (Database-Grounded)</h1>
        <p className="text-sm text-slate-500">
          Every quantity, probability, batch ID, and facility metric is queried directly from verified database and ML records.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {SAMPLE_QUESTIONS.map((sq) => (
          <button
            key={sq}
            type="button"
            onClick={() => ask(sq)}
            className="text-xs px-3 py-1.5 rounded-full bg-white border border-slate-200 hover:border-teal-500 hover:bg-teal-50/40 text-navy-900 transition-colors"
          >
            {sq}
          </button>
        ))}
      </div>

      <div className="card-panel p-5 space-y-4 min-h-[380px] flex flex-col justify-between">
        <div role="log" aria-live="polite" aria-label="AI Decision Assistant conversation" className="space-y-4 max-h-[480px] overflow-y-auto pr-1">
          {turns.map((t, i) => (
            <div key={i} className={`flex ${t.role === "user" ? "justify-end" : "justify-start"}`}>
              <div
                className={`max-w-3xl rounded-2xl px-4 py-3 text-xs leading-relaxed ${
                  t.role === "user"
                    ? "bg-navy-900 text-white"
                    : "bg-slate-50 border border-slate-200 text-slate-800"
                }`}
              >
                {t.role === "assistant" && (
                  <div className="flex items-center gap-1.5 text-[11px] font-semibold text-teal-700 mb-1">
                    <Bot className="w-3.5 h-3.5" />
                    <span>{t.source || "Grounded Layer"}</span>
                  </div>
                )}
                <pre className="whitespace-pre-wrap font-sans">{t.text}</pre>
              </div>
            </div>
          ))}
          {loading && (
            <div role="status" className="text-xs text-slate-600">
              Querying live ML predictions & optimization records...
            </div>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            ask(question);
          }}
          className="flex gap-2 pt-3 border-t border-slate-200"
        >
          <label htmlFor="assistant-query-input" className="sr-only">
            Ask a supply-chain intelligence question
          </label>
          <input
            id="assistant-query-input"
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder="Ask a supply-chain intelligence question..."
            className="flex-1 px-4 py-2.5 rounded-xl border border-slate-300 text-xs focus:outline-none focus:ring-2 focus:ring-teal-500"
          />
          <button
            type="submit"
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
          >
            <Send className="w-4 h-4" /> Ask
          </button>
        </form>
      </div>
    </div>
  );
};
