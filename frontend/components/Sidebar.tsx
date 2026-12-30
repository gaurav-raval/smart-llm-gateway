"use client";

import {
  Activity,
  Database,
  LayoutDashboard,
  List,
  Server,
  TerminalSquare,
} from "lucide-react";

export type NavSection =
  | "overview"
  | "playground"
  | "requests"
  | "cache"
  | "providers";

interface SidebarProps {
  active: NavSection;
  onSelect: (section: NavSection) => void;
  backendHealthy: boolean | null;
}

const NAV_ITEMS: Array<{
  id: NavSection;
  label: string;
  icon: typeof LayoutDashboard;
}> = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "playground", label: "Playground", icon: TerminalSquare },
  { id: "requests", label: "Requests", icon: List },
  { id: "cache", label: "Cache", icon: Database },
  { id: "providers", label: "Providers", icon: Server },
];

export default function Sidebar({
  active,
  onSelect,
  backendHealthy,
}: SidebarProps) {
  return (
    <aside className="w-full md:w-60 shrink-0 border-b md:border-b-0 md:border-r border-slate-800 bg-surface-900 flex flex-col">
      <div className="p-5 border-b border-slate-800">
        <div className="flex items-center gap-2.5">
          <div className="h-8 w-8 rounded-lg bg-indigo-500/20 border border-indigo-500/40 flex items-center justify-center">
            <Activity className="h-4 w-4 text-indigo-400" />
          </div>
          <div>
            <h1 className="text-sm font-semibold text-white tracking-tight">
              Smart LLM Gateway
            </h1>
            <p className="text-[11px] text-slate-400">Portfolio MVP</p>
          </div>
        </div>
      </div>

      <nav className="p-3 flex md:flex-col gap-1 overflow-x-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = active === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onSelect(item.id)}
              className={`flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors whitespace-nowrap ${
                isActive
                  ? "bg-indigo-500/15 text-indigo-300 border border-indigo-500/30"
                  : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60 border border-transparent"
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      <div className="hidden md:block mt-auto p-4 border-t border-slate-800 text-xs text-slate-400">
        <div className="flex items-center gap-2">
          <span
            className={`h-2 w-2 rounded-full ${
              backendHealthy === true
                ? "bg-emerald-400"
                : backendHealthy === false
                ? "bg-rose-400"
                : "bg-slate-500"
            }`}
          />
          <span>
            {backendHealthy === true
              ? "Gateway reachable"
              : backendHealthy === false
              ? "Gateway unreachable"
              : "Checking status..."}
          </span>
        </div>
      </div>
    </aside>
  );
}
