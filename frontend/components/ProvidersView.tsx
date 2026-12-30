"use client";

import { ProvidersStatusResponse } from "@/lib/api";

interface ProvidersViewProps {
  data: ProvidersStatusResponse | null;
  error: string | null;
  adminKeySet: boolean;
}

export default function ProvidersView({
  data,
  error,
  adminKeySet,
}: ProvidersViewProps) {
  if (!adminKeySet) {
    return (
      <div className="rounded-xl border border-slate-800 bg-surface-900 p-8 text-center text-sm text-slate-400">
        Enter your <code className="text-indigo-300">ADMIN_API_KEY</code> to
        view provider configuration status.
      </div>
    );
  }
  if (error) {
    return (
      <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-5 text-sm text-rose-200">
        {error}
      </div>
    );
  }
  if (!data) {
    return (
      <div className="rounded-xl border border-slate-800 bg-surface-900 p-8 text-center text-sm text-slate-400">
        Loading provider status...
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {data.limited_mode ? (
        <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200">
          Running in <strong>limited mode</strong>: not all provider API keys
          are configured. The gateway starts cleanly with one (or zero) keys,
          and fallback requires a configured secondary provider.
        </div>
      ) : null}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {data.providers.map((p) => (
          <div
            key={p.provider}
            className="rounded-xl border border-slate-800 bg-surface-900 p-5 space-y-3"
          >
            <div className="flex items-center justify-between">
              <div>
                <h3 className="text-base font-semibold text-white capitalize">
                  {p.provider}
                </h3>
                <p className="text-xs text-slate-400">
                  Env var: <code>{p.api_key_env}</code>
                </p>
              </div>
              <span
                className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                  p.configured
                    ? "bg-emerald-500/15 text-emerald-300"
                    : "bg-slate-700/70 text-slate-300"
                }`}
              >
                {p.configured ? "Configured" : "Not configured"}
              </span>
            </div>

            <div className="flex flex-wrap gap-2 text-[11px]">
              {p.is_primary_provider ? (
                <span className="rounded bg-indigo-500/15 px-2 py-0.5 text-indigo-300">
                  Primary
                </span>
              ) : null}
              {p.is_fallback_provider ? (
                <span className="rounded bg-amber-500/15 px-2 py-0.5 text-amber-300">
                  Fallback
                </span>
              ) : null}
            </div>

            <div>
              <p className="text-xs text-slate-400 mb-1.5">Allowlisted models</p>
              <div className="flex flex-wrap gap-1.5">
                {p.models.map((m) => (
                  <code
                    key={m}
                    className="rounded bg-surface-800 px-2 py-1 text-xs text-slate-200"
                  >
                    {m}
                  </code>
                ))}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
