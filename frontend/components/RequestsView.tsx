"use client";

import {
  RequestLogsPage,
  formatCost,
  formatLatency,
  formatNumber,
} from "@/lib/api";

interface RequestsViewProps {
  page: RequestLogsPage | null;
  loading: boolean;
  error: string | null;
  adminKeySet: boolean;
  onPageChange: (offset: number) => void;
}

export default function RequestsView({
  page,
  loading,
  error,
  adminKeySet,
  onPageChange,
}: RequestsViewProps) {
  if (!adminKeySet) {
    return (
      <div className="rounded-xl border border-slate-800 bg-surface-900 p-8 text-center text-sm text-slate-400">
        Enter your <code className="text-indigo-300">ADMIN_API_KEY</code> to
        view stored request logs.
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
  if (!page || page.items.length === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-surface-900 p-8 text-center text-sm text-slate-400">
        {loading ? "Loading request history..." : "No requests recorded yet."}
      </div>
    );
  }

  const canPrev = page.offset > 0;
  const canNext = page.offset + page.limit < page.total;

  return (
    <div className="rounded-xl border border-slate-800 bg-surface-900 overflow-hidden">
      <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
        <div>
          <h3 className="text-sm font-semibold text-white">Request History</h3>
          <p className="text-xs text-slate-400">
            Showing {page.offset + 1}–
            {Math.min(page.offset + page.items.length, page.total)} of{" "}
            {page.total}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            disabled={!canPrev}
            onClick={() => onPageChange(Math.max(0, page.offset - page.limit))}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800 disabled:opacity-40"
          >
            Previous
          </button>
          <button
            disabled={!canNext}
            onClick={() => onPageChange(page.offset + page.limit)}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      </div>

      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs">
          <thead className="bg-surface-800 text-slate-400 uppercase">
            <tr>
              <th className="px-4 py-3">Time</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Model / Provider</th>
              <th className="px-4 py-3">Route</th>
              <th className="px-4 py-3">Cache</th>
              <th className="px-4 py-3">Latency</th>
              <th className="px-4 py-3">Tokens</th>
              <th className="px-4 py-3">Est. Cost</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {page.items.map((row) => (
              <tr key={row.request_id} className="hover:bg-slate-800/40">
                <td className="px-4 py-3 text-slate-400 whitespace-nowrap">
                  {new Date(row.timestamp).toLocaleTimeString()}
                </td>
                <td className="px-4 py-3">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                      row.success
                        ? "bg-emerald-500/15 text-emerald-300"
                        : "bg-rose-500/15 text-rose-300"
                    }`}
                  >
                    {row.success ? "OK" : row.error_type || "ERR"}
                  </span>
                </td>
                <td className="px-4 py-3 font-mono text-slate-200">
                  {row.selected_model}
                  <div className="text-[11px] text-slate-500">
                    {row.provider}
                    {row.fallback_used ? " · fallback" : ""}
                    {row.retry_count > 0 ? ` · ${row.retry_count} retry` : ""}
                  </div>
                </td>
                <td className="px-4 py-3 text-slate-300">
                  {row.routing_category || "—"}
                </td>
                <td className="px-4 py-3">
                  <span
                    className={`rounded px-2 py-0.5 text-[11px] ${
                      row.cache_status === "hit"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : row.cache_status === "bypassed"
                        ? "bg-amber-500/15 text-amber-300"
                        : "bg-slate-700/60 text-slate-300"
                    }`}
                  >
                    {row.cache_status.toUpperCase()}
                  </span>
                </td>
                <td className="px-4 py-3 text-slate-300">
                  {formatLatency(row.latency_ms)}
                </td>
                <td className="px-4 py-3 text-slate-300">
                  {formatNumber(row.total_tokens)}
                </td>
                <td className="px-4 py-3 text-slate-300">
                  {formatCost(row.estimated_cost_usd)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
