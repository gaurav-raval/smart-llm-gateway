"use client";

import { CacheStats } from "@/lib/api";

interface CacheViewProps {
  stats: CacheStats | null;
  error: string | null;
  adminKeySet: boolean;
}

export default function CacheView({
  stats,
  error,
  adminKeySet,
}: CacheViewProps) {
  if (!adminKeySet) {
    return (
      <div className="rounded-xl border border-slate-800 bg-surface-900 p-8 text-center text-sm text-slate-400">
        Enter your <code className="text-indigo-300">ADMIN_API_KEY</code> to
        inspect semantic cache stats.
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
  if (!stats) {
    return (
      <div className="rounded-xl border border-slate-800 bg-surface-900 p-8 text-center text-sm text-slate-400">
        Loading cache stats...
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-800 bg-surface-900 p-4">
          <p className="text-xs uppercase text-slate-400">Status</p>
          <p className="mt-2 text-2xl font-semibold text-white">
            {stats.enabled ? "Enabled" : "Disabled"}
          </p>
          <p className="mt-1 text-xs text-slate-400">{stats.backend}</p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-surface-900 p-4">
          <p className="text-xs uppercase text-slate-400">Hit Rate</p>
          <p className="mt-2 text-2xl font-semibold text-white">
            {(stats.hit_rate * 100).toFixed(1)}%
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {stats.hits} hits · {stats.misses} misses · {stats.bypassed} bypassed
          </p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-surface-900 p-4">
          <p className="text-xs uppercase text-slate-400">Threshold / TTL</p>
          <p className="mt-2 text-2xl font-semibold text-white">
            {stats.similarity_threshold}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            TTL: {stats.ttl_seconds}s
          </p>
        </div>
        <div className="rounded-xl border border-slate-800 bg-surface-900 p-4">
          <p className="text-xs uppercase text-slate-400">Vector Entries</p>
          <p className="mt-2 text-2xl font-semibold text-white">
            {stats.entry_count}
          </p>
          <p className="mt-1 text-xs text-slate-400">
            {stats.embedding_provider} ({stats.embedding_model})
          </p>
        </div>
      </div>

      <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-xs text-amber-200 leading-relaxed">
        <strong>Design note:</strong> {stats.note} Semantic similarity can
        occasionally return a wrong answer for adjacent prompts — tune{" "}
        <code>CACHE_SIMILARITY_THRESHOLD</code> to balance hit rate against
        precision.
      </div>
    </div>
  );
}
