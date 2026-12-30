"use client";

import { FormEvent, useState } from "react";
import { Loader2, Send } from "lucide-react";
import {
  ChatCompletionResponse,
  ModelInfo,
  formatCost,
  formatLatency,
  formatNumber,
  sendChatCompletion,
} from "@/lib/api";

interface PlaygroundViewProps {
  gatewayKey: string;
  models: ModelInfo[];
  onRequestCompleted: () => void;
}

export default function PlaygroundView({
  gatewayKey,
  models,
  onRequestCompleted,
}: PlaygroundViewProps) {
  const [selectedModel, setSelectedModel] = useState("auto");
  const [prompt, setPrompt] = useState("");
  const [systemPrompt, setSystemPrompt] = useState("");
  const [cacheEnabled, setCacheEnabled] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [response, setResponse] = useState<ChatCompletionResponse | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!gatewayKey.trim()) {
      setError("Enter your GATEWAY_API_KEY in the top bar before sending.");
      return;
    }
    if (!prompt.trim()) {
      setError("Please enter a prompt.");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const result = await sendChatCompletion(gatewayKey, {
        model: selectedModel,
        prompt: prompt.trim(),
        systemPrompt,
        cacheEnabled,
        label: "playground",
      });
      setResponse(result);
      onRequestCompleted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed.");
      setResponse(null);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-slate-800 bg-surface-900 p-5 space-y-4"
      >
        <div>
          <h3 className="text-sm font-semibold text-white">LLM Playground</h3>
          <p className="text-xs text-slate-400">
            Calls <code className="text-slate-300">POST /v1/chat/completions</code>{" "}
            through the gateway.
          </p>
        </div>

        <div className="space-y-1.5">
          <label className="text-xs font-medium text-slate-300">Model</label>
          <select
            value={selectedModel}
            onChange={(e) => setSelectedModel(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-surface-800 px-3 py-2 text-sm text-white focus:border-indigo-500 focus:outline-none"
          >
            <option value="auto">auto (rule-based routing)</option>
            {models.map((m) => (
              <option key={m.model_id} value={m.model_id}>
                {m.display_name} ({m.provider})
                {m.configured ? "" : " — key not set"}
              </option>
            ))}
          </select>
        </div>

        <div className="space-y-1.5">
          <label className="text-xs font-medium text-slate-300">
            System Prompt (optional)
          </label>
          <input
            type="text"
            value={systemPrompt}
            onChange={(e) => setSystemPrompt(e.target.value)}
            placeholder="e.g., Be concise and clear."
            className="w-full rounded-lg border border-slate-700 bg-surface-800 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none"
          />
        </div>

        <div className="space-y-1.5">
          <label className="text-xs font-medium text-slate-300">Prompt</label>
          <textarea
            rows={6}
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="Try: Explain how Redis caching works — or paste a Python coding question to test auto routing."
            className="w-full rounded-lg border border-slate-700 bg-surface-800 px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-indigo-500 focus:outline-none resize-y"
          />
        </div>

        <label className="flex items-center gap-2 text-xs text-slate-300 cursor-pointer">
          <input
            type="checkbox"
            checked={cacheEnabled}
            onChange={(e) => setCacheEnabled(e.target.checked)}
            className="rounded border-slate-600 bg-surface-800 text-indigo-500 focus:ring-indigo-500"
          />
          Enable semantic cache for this request
        </label>

        {error ? (
          <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
            {error}
          </div>
        ) : null}

        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white hover:bg-indigo-500 disabled:opacity-50 transition-colors w-full"
        >
          {loading ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" />
              Sending...
            </>
          ) : (
            <>
              <Send className="h-4 w-4" />
              Send Request
            </>
          )}
        </button>
      </form>

      <div className="rounded-xl border border-slate-800 bg-surface-900 p-5 flex flex-col">
        <h3 className="text-sm font-semibold text-white">Response</h3>
        {!response ? (
          <div className="flex-1 flex items-center justify-center text-sm text-slate-500 py-12 text-center">
            Send a request to inspect the response, routing decision, cache
            status, latency, tokens, and estimated cost.
          </div>
        ) : (
          <div className="mt-4 space-y-4">
            <div className="flex flex-wrap gap-2 text-xs">
              <span className="rounded-full bg-indigo-500/15 px-2.5 py-1 text-indigo-300 font-mono">
                {response.model} ({response.provider})
              </span>
              <span
                className={`rounded-full px-2.5 py-1 font-medium ${
                  response.cache_hit
                    ? "bg-emerald-500/15 text-emerald-300"
                    : "bg-slate-700/70 text-slate-200"
                }`}
              >
                Cache: {response.cache_status.toUpperCase()}
                {response.cache_similarity !== null
                  ? ` (${(response.cache_similarity * 100).toFixed(1)}%)`
                  : ""}
              </span>
              {response.fallback_used ? (
                <span className="rounded-full bg-amber-500/15 px-2.5 py-1 text-amber-300">
                  Fallback used
                </span>
              ) : null}
            </div>

            <div className="rounded-lg border border-slate-800 bg-surface-950 p-4 text-sm text-slate-100 whitespace-pre-wrap leading-relaxed max-h-80 overflow-y-auto">
              {response.content}
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="rounded-lg bg-surface-800 p-2.5">
                <p className="text-slate-400">Latency</p>
                <p className="mt-0.5 font-medium text-white">
                  {formatLatency(response.latency_ms)}
                </p>
              </div>
              <div className="rounded-lg bg-surface-800 p-2.5">
                <p className="text-slate-400">Tokens</p>
                <p className="mt-0.5 font-medium text-white">
                  {formatNumber(response.usage.total_tokens)}
                </p>
              </div>
              <div className="rounded-lg bg-surface-800 p-2.5">
                <p className="text-slate-400">Est. Cost</p>
                <p className="mt-0.5 font-medium text-white">
                  {formatCost(response.estimated_cost_usd)}
                </p>
              </div>
              <div className="rounded-lg bg-surface-800 p-2.5">
                <p className="text-slate-400">Retries</p>
                <p className="mt-0.5 font-medium text-white">
                  {response.retry_count}
                </p>
              </div>
            </div>

            <div className="rounded-lg bg-surface-800/60 px-3 py-2 text-xs text-slate-300">
              <span className="text-slate-400">Routing ({response.routing_category}):</span>{" "}
              {response.routing_reason}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
