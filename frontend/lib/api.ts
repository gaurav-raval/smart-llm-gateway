// Typed API client for Smart LLM Gateway backend endpoints.
// Zero mock or hardcoded metrics live here — all data comes from the backend.

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

export interface ModelInfo {
  model_id: string;
  provider: string;
  display_name: string;
  configured: boolean;
  input_cost_per_1m_tokens: number | null;
  output_cost_per_1m_tokens: number | null;
  cost_is_estimate: boolean;
  description: string;
}

export interface ModelsListResponse {
  models: ModelInfo[];
  default_primary_model: string;
  default_fallback_model: string;
  auto_routing_enabled: boolean;
}

export interface ChatCompletionResponse {
  request_id: string;
  content: string;
  model: string;
  provider: string;
  requested_model: string;
  routing_category: string;
  routing_reason: string;
  cache_hit: boolean;
  cache_status: "hit" | "miss" | "bypassed";
  cache_similarity: number | null;
  latency_ms: number;
  usage: {
    input_tokens: number | null;
    output_tokens: number | null;
    total_tokens: number | null;
  };
  estimated_cost_usd: number | null;
  cost_is_estimate: boolean;
  fallback_used: boolean;
  retry_count: number;
  primary_model_failed: string | null;
  primary_error: string | null;
}

export interface MetricsSummary {
  total_requests: number;
  successful_requests: number;
  failed_requests: number;
  cache_hits: number;
  cache_misses: number;
  cache_bypassed: number;
  cache_hit_rate: number;
  fallback_count: number;
  average_latency_ms: number | null;
  total_input_tokens: number | null;
  total_output_tokens: number | null;
  total_tokens: number | null;
  estimated_total_cost_usd: number | null;
  cost_is_estimate: boolean;
}

export interface ModelMetricItem {
  selected_model: string;
  provider: string;
  request_count: number;
  success_count: number;
  failure_count: number;
  cache_hits: number;
  fallback_count: number;
  average_latency_ms: number | null;
  total_tokens: number | null;
  estimated_cost_usd: number | null;
}

export interface RequestLogItem {
  request_id: string;
  timestamp: string;
  requested_model: string;
  selected_model: string;
  provider: string;
  routing_category: string | null;
  routing_reason: string | null;
  cache_hit: boolean;
  cache_status: "hit" | "miss" | "bypassed";
  cache_similarity: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  estimated_cost_usd: number | null;
  latency_ms: number;
  success: boolean;
  error_type: string | null;
  error_message: string | null;
  fallback_used: boolean;
  primary_model_failed: string | null;
  retry_count: number;
  request_label: string | null;
}

export interface RequestLogsPage {
  items: RequestLogItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface CacheStats {
  enabled: boolean;
  backend: string;
  embedding_provider: string;
  embedding_model: string;
  similarity_threshold: number;
  ttl_seconds: number;
  entry_count: number;
  hits: number;
  misses: number;
  bypassed: number;
  hit_rate: number;
  note: string;
}

export interface ProviderStatusItem {
  provider: string;
  api_key_env: string;
  configured: boolean;
  models: string[];
  is_primary_provider: boolean;
  is_fallback_provider: boolean;
}

export interface ProvidersStatusResponse {
  providers: ProviderStatusItem[];
  limited_mode: boolean;
}

export interface ReadinessResponse {
  status: string;
  database: string;
  redis: string;
  providers: Record<string, boolean>;
  limited_mode: boolean;
  inference_ready: boolean;
}

async function parseErrorMessage(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
    if (typeof data?.detail?.message === "string") return data.detail.message;
    return `Request failed with HTTP ${res.status}`;
  } catch {
    return `Request failed with HTTP ${res.status}`;
  }
}

function authHeaders(apiKey: string): Record<string, string> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (apiKey.trim()) {
    headers["Authorization"] = `Bearer ${apiKey.trim()}`;
  }
  return headers;
}

export async function fetchReadiness(): Promise<ReadinessResponse> {
  const res = await fetch(`${API_BASE_URL}/ready`, { cache: "no-store" });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export async function fetchModels(): Promise<ModelsListResponse> {
  const res = await fetch(`${API_BASE_URL}/v1/models`, { cache: "no-store" });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export async function sendChatCompletion(
  gatewayKey: string,
  payload: {
    model: string;
    prompt: string;
    systemPrompt?: string;
    temperature?: number;
    maxTokens?: number;
    cacheEnabled: boolean;
    label?: string;
  }
): Promise<ChatCompletionResponse> {
  const messages: Array<{ role: "system" | "user"; content: string }> = [];
  if (payload.systemPrompt?.trim()) {
    messages.push({ role: "system", content: payload.systemPrompt.trim() });
  }
  messages.push({ role: "user", content: payload.prompt });

  const body: Record<string, unknown> = {
    model: payload.model,
    messages,
    cache_enabled: payload.cacheEnabled,
  };
  if (payload.temperature !== undefined) body.temperature = payload.temperature;
  if (payload.maxTokens !== undefined) body.max_tokens = payload.maxTokens;
  if (payload.label?.trim()) body.metadata = { label: payload.label.trim() };

  const res = await fetch(`${API_BASE_URL}/v1/chat/completions`, {
    method: "POST",
    headers: authHeaders(gatewayKey),
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export async function fetchMetricsSummary(
  adminKey: string
): Promise<MetricsSummary> {
  const res = await fetch(`${API_BASE_URL}/admin/metrics/summary`, {
    headers: authHeaders(adminKey),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export async function fetchModelMetrics(
  adminKey: string
): Promise<{ models: ModelMetricItem[] }> {
  const res = await fetch(`${API_BASE_URL}/admin/metrics/models`, {
    headers: authHeaders(adminKey),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export async function fetchRequestLogs(
  adminKey: string,
  limit = 20,
  offset = 0
): Promise<RequestLogsPage> {
  const res = await fetch(
    `${API_BASE_URL}/admin/requests?limit=${limit}&offset=${offset}`,
    {
      headers: authHeaders(adminKey),
      cache: "no-store",
    }
  );
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export async function fetchCacheStats(adminKey: string): Promise<CacheStats> {
  const res = await fetch(`${API_BASE_URL}/admin/cache/stats`, {
    headers: authHeaders(adminKey),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export async function fetchProvidersStatus(
  adminKey: string
): Promise<ProvidersStatusResponse> {
  const res = await fetch(`${API_BASE_URL}/admin/providers`, {
    headers: authHeaders(adminKey),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(await parseErrorMessage(res));
  return res.json();
}

export function formatCost(cost: number | null | undefined): string {
  if (cost === null || cost === undefined) return "N/A";
  if (cost === 0) return "$0.00";
  if (cost < 0.0001) return `$${cost.toFixed(6)}`;
  return `$${cost.toFixed(5)}`;
}

export function formatLatency(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return "N/A";
  return `${ms.toFixed(1)} ms`;
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return "N/A";
  return value.toLocaleString();
}
