"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  MetricsSummary,
  ModelMetricItem,
  RequestLogItem,
  formatCost,
  formatLatency,
  formatNumber,
} from "@/lib/api";

interface OverviewViewProps {
  summary: MetricsSummary | null;
  modelMetrics: ModelMetricItem[];
  recentRequests: RequestLogItem[];
  loading: boolean;
  error: string | null;
  adminKeySet: boolean;
}

function MetricCard({
  label,
  value,
  subtext,
}: {
  label: string;
  value: string;
  subtext?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-800 bg-surface-900 p-4">
      <p className="text-xs font-medium uppercase tracking-wider text-slate-400">
        {label}
      </p>
      <p className="mt-2 text-2xl font-semibold text-white">{value}</p>
      {subtext ? (
        <p className="mt-1 text-xs text-slate-400">{subtext}</p>
      ) : null}
    </div>
  );
}

export default function OverviewView({
  summary,
  modelMetrics,
  recentRequests,
  loading,
  error,
  adminKeySet,
}: OverviewViewProps) {
  if (!adminKeySet) {
    return (
      <div className="rounded-xl border border-slate-800 bg-surface-900 p-8 text-center">
        <h3 className="text-base font-medium text-white">
          Admin API key required
        </h3>
        <p className="mt-2 text-sm text-slate-400">
          Enter your <code className="text-indigo-300">ADMIN_API_KEY</code> in
          the top bar to load live metrics from{" "}
          <code className="text-slate-300">/admin/metrics/summary</code>.
        </p>
      </div>
    );
  }

  if (loading && !summary) {
    return (
      <div className="rounded-xl border border-slate-800 bg-surface-900 p-8 text-center text-sm text-slate-400">
        Loading live metrics from backend...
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

  if (!summary || summary.total_requests === 0) {
    return (
      <div className="rounded-xl border border-slate-800 bg-surface-900 p-10 text-center">
        <h3 className="text-base font-medium text-white">No requests yet</h3>
        <p className="mt-2 text-sm text-slate-400">
          Send a prompt from the Playground (or via{" "}
          <code className="text-slate-300">POST /v1/chat/completions</code>) to
          populate real metrics, charts, and request history.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          label="Total Requests"
          value={formatNumber(summary.total_requests)}
          subtext={`${summary.successful_requests} succeeded · ${summary.failed_requests} failed`}
        />
        <MetricCard
          label="Cache Hit Rate"
          value={`${(summary.cache_hit_rate * 100).toFixed(1)}%`}
          subtext={`${summary.cache_hits} hits · ${summary.cache_misses} misses · ${summary.cache_bypassed} bypassed`}
        />
        <MetricCard
          label="Avg Latency"
          value={formatLatency(summary.average_latency_ms)}
          subtext={`${summary.fallback_count} fallback request(s)`}
        />
        <MetricCard
          label="Estimated Total Cost"
          value={formatCost(summary.estimated_total_cost_usd)}
          subtext={`Estimate · ${formatNumber(summary.total_tokens)} total tokens`}
        />
      </div>

      {modelMetrics.length > 0 ? (
        <div className="rounded-xl border border-slate-800 bg-surface-900 p-5">
          <div className="mb-4">
            <h3 className="text-sm font-semibold text-white">
              Requests by Model
            </h3>
            <p className="text-xs text-slate-400">
              Aggregated directly from SQLite request logs
            </p>
          </div>
          <div className="h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={modelMetrics}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                <XAxis
                  dataKey="selected_model"
                  stroke="#94a3b8"
                  fontSize={12}
                />
                <YAxis stroke="#94a3b8" fontSize={12} allowDecimals={false} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "#0f131b",
                    borderColor: "#334155",
                    borderRadius: "8px",
                    fontSize: "12px",
                  }}
                />
                <Bar
                  dataKey="request_count"
                  name="Requests"
                  fill="#6366f1"
                  radius={[4, 4, 0, 0]}
                />
                <Bar
                  dataKey="cache_hits"
                  name="Cache Hits"
                  fill="#10b981"
                  radius={[4, 4, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      ) : null}

      <div className="rounded-xl border border-slate-800 bg-surface-900 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800">
          <h3 className="text-sm font-semibold text-white">Recent Requests</h3>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-surface-800 text-slate-400 uppercase">
              <tr>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Model</th>
                <th className="px-4 py-3">Cache</th>
                <th className="px-4 py-3">Latency</th>
                <th className="px-4 py-3">Tokens</th>
                <th className="px-4 py-3">Est. Cost</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800">
              {recentRequests.slice(0, 8).map((row) => (
                <tr key={row.request_id} className="hover:bg-slate-800/40">
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded-full px-2 py-0.5 text-[11px] font-medium ${
                        row.success
                          ? "bg-emerald-500/15 text-emerald-300"
                          : "bg-rose-500/15 text-rose-300"
                      }`}
                    >
                      {row.success ? "OK" : "ERR"}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-mono text-slate-200">
                    {row.selected_model}
                    {row.fallback_used ? (
                      <span className="ml-2 rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] text-amber-300">
                        fallback
                      </span>
                    ) : null}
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
    </div>
  );
}
