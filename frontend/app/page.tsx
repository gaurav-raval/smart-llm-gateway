"use client";

import { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import Sidebar, { NavSection } from "@/components/Sidebar";
import OverviewView from "@/components/OverviewView";
import PlaygroundView from "@/components/PlaygroundView";
import RequestsView from "@/components/RequestsView";
import CacheView from "@/components/CacheView";
import ProvidersView from "@/components/ProvidersView";
import {
  CacheStats,
  MetricsSummary,
  ModelInfo,
  ModelMetricItem,
  ProvidersStatusResponse,
  RequestLogsPage,
  fetchCacheStats,
  fetchMetricsSummary,
  fetchModelMetrics,
  fetchModels,
  fetchProvidersStatus,
  fetchReadiness,
  fetchRequestLogs,
} from "@/lib/api";

export default function HomePage() {
  const [section, setSection] = useState<NavSection>("overview");
  const [gatewayKey, setGatewayKey] = useState("");
  const [adminKey, setAdminKey] = useState("");

  const [backendHealthy, setBackendHealthy] = useState<boolean | null>(null);
  const [models, setModels] = useState<ModelInfo[]>([]);

  const [summary, setSummary] = useState<MetricsSummary | null>(null);
  const [modelMetrics, setModelMetrics] = useState<ModelMetricItem[]>([]);
  const [requestsPage, setRequestsPage] = useState<RequestLogsPage | null>(null);
  const [cacheStats, setCacheStats] = useState<CacheStats | null>(null);
  const [providersData, setProvidersData] =
    useState<ProvidersStatusResponse | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPublic = useCallback(async () => {
    try {
      const [ready, modelsRes] = await Promise.all([
        fetchReadiness(),
        fetchModels(),
      ]);
      setBackendHealthy(ready.database === "ok");
      setModels(modelsRes.models);
    } catch {
      setBackendHealthy(false);
    }
  }, []);

  const loadAdmin = useCallback(
    async (offset = 0) => {
      if (!adminKey.trim()) return;
      setLoading(true);
      setError(null);
      try {
        const [sum, mod, reqs, cache, prov] = await Promise.all([
          fetchMetricsSummary(adminKey),
          fetchModelMetrics(adminKey),
          fetchRequestLogs(adminKey, 20, offset),
          fetchCacheStats(adminKey),
          fetchProvidersStatus(adminKey),
        ]);
        setSummary(sum);
        setModelMetrics(mod.models);
        setRequestsPage(reqs);
        setCacheStats(cache);
        setProvidersData(prov);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load admin metrics."
        );
      } finally {
        setLoading(false);
      }
    },
    [adminKey]
  );

  useEffect(() => {
    loadPublic();
  }, [loadPublic]);

  useEffect(() => {
    if (adminKey.trim()) {
      loadAdmin(0);
    }
  }, [adminKey, loadAdmin]);

  return (
    <div className="min-h-screen flex flex-col md:flex-row bg-surface-950 text-slate-100">
      <Sidebar
        active={section}
        onSelect={setSection}
        backendHealthy={backendHealthy}
      />

      <main className="flex-1 min-w-0 flex flex-col">
        <header className="border-b border-slate-800 bg-surface-900/70 px-6 py-4 flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-white capitalize">
              {section}
            </h2>
            <p className="text-xs text-slate-400">
              Keys stay in browser memory only and are never displayed or saved.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <input
              type="password"
              value={gatewayKey}
              onChange={(e) => setGatewayKey(e.target.value)}
              placeholder="GATEWAY_API_KEY"
              className="rounded-lg border border-slate-700 bg-surface-800 px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none w-44"
            />
            <input
              type="password"
              value={adminKey}
              onChange={(e) => setAdminKey(e.target.value)}
              placeholder="ADMIN_API_KEY"
              className="rounded-lg border border-slate-700 bg-surface-800 px-3 py-1.5 text-xs text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none w-44"
            />
            <button
              onClick={() => {
                loadPublic();
                if (adminKey.trim()) loadAdmin(requestsPage?.offset ?? 0);
              }}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-surface-800 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-700 transition-colors"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
              Refresh
            </button>
          </div>
        </header>

        <div className="p-6 max-w-6xl w-full mx-auto">
          {section === "overview" ? (
            <OverviewView
              summary={summary}
              modelMetrics={modelMetrics}
              recentRequests={requestsPage?.items ?? []}
              loading={loading}
              error={error}
              adminKeySet={Boolean(adminKey.trim())}
            />
          ) : null}

          {section === "playground" ? (
            <PlaygroundView
              gatewayKey={gatewayKey}
              models={models}
              onRequestCompleted={() => {
                if (adminKey.trim()) loadAdmin(0);
              }}
            />
          ) : null}

          {section === "requests" ? (
            <RequestsView
              page={requestsPage}
              loading={loading}
              error={error}
              adminKeySet={Boolean(adminKey.trim())}
              onPageChange={(offset) => loadAdmin(offset)}
            />
          ) : null}

          {section === "cache" ? (
            <CacheView
              stats={cacheStats}
              error={error}
              adminKeySet={Boolean(adminKey.trim())}
            />
          ) : null}

          {section === "providers" ? (
            <ProvidersView
              data={providersData}
              error={error}
              adminKeySet={Boolean(adminKey.trim())}
            />
          ) : null}
        </div>
      </main>
    </div>
  );
}
