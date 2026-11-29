"use client";
import { createContext, useContext } from "react";
import type { Overlays } from "./MapView";

export type Ctx = {
  meta: any;
  user: any;
  lang: string; // output (narration) language
  inputLang: string; // contribution / speech language
  setOverlays: (o: Overlays) => void;
  refreshNetwork: () => Promise<void>;
  toast: (msg: string, kind?: "ok" | "err") => void;
  startNav: (planId: string, option: string) => void;
  goto: (tab: string) => void;
};
export const AppCtx = createContext<Ctx>(null as any);
export const useApp = () => useContext(AppCtx);

export const MODE_LABEL: Record<string, { icon: string; label: string }> = {
  walking: { icon: "🚶", label: "Walk" },
  bicycle: { icon: "🚲", label: "Cycle" },
  motorbike: { icon: "🏍️", label: "Bike" },
  car: { icon: "🚗", label: "Car" },
};

export const ACTION_LABEL: Record<string, { icon: string; label: string }> = {
  start: { icon: "●", label: "Start" },
  turn_left: { icon: "↰", label: "Turn left" },
  turn_right: { icon: "↱", label: "Turn right" },
  continue_straight: { icon: "↑", label: "Straight" },
  pass: { icon: "↑", label: "Continue past" },
  u_turn: { icon: "↶", label: "U-turn" },
  arrive: { icon: "◎", label: "Arrive" },
};

const STATUS_STYLE: Record<string, string> = {
  verified_active: "bg-teal-100 text-teal-800",
  pending_community_verification: "bg-amber-100 text-amber-900",
  awaiting_geographical_evidence: "bg-sky-100 text-sky-900",
  awaiting_clarification: "bg-violet-100 text-violet-900",
  draft: "bg-stone-100 text-stone-700",
  disputed: "bg-red-100 text-red-800",
  temporarily_unavailable: "bg-red-100 text-red-800",
  rejected: "bg-stone-200 text-stone-600",
};
export function StatusChip({ status }: { status: string }) {
  return <span className={`chip ${STATUS_STYLE[status] || "bg-stone-100 text-stone-700"}`}>{status.replace(/_/g, " ")}</span>;
}

export function ModePicker({ value, onChange }: { value: string; onChange: (m: string) => void }) {
  return (
    <div className="grid grid-cols-4 gap-2" role="radiogroup" aria-label="Travel mode">
      {Object.entries(MODE_LABEL).map(([m, { icon, label }]) => (
        <button key={m} role="radio" aria-checked={value === m} onClick={() => onChange(m)}
          className={`rounded-xl border px-2 py-2 text-center text-sm font-semibold ${value === m ? "border-saffron-600 bg-saffron-50 text-saffron-700" : "border-stone-200 bg-white text-stone-700"}`}>
          <div className="text-xl" aria-hidden>{icon}</div>{label}
        </button>
      ))}
    </div>
  );
}

/** Delhi Metro style vertical stage list. */
export function MetroLine({ items, current, done }: {
  items: { sequence: number; title: string; subtitle?: string; action?: string; community?: boolean; muted?: boolean }[];
  current?: number | null;
  done?: number[];
}) {
  return (
    <ol className="relative ml-3">
      {items.map((it, i) => {
        const isDone = done?.includes(it.sequence);
        const isNext = current === it.sequence;
        const last = i === items.length - 1;
        return (
          <li key={it.sequence} className="relative pb-4 pl-8">
            {!last && <span className={`absolute left-[7px] top-4 h-full w-1 rounded ${it.community || items[i + 1]?.community ? "bg-teal-600" : "bg-saffron-500"} ${isDone ? "opacity-40" : ""}`} />}
            <span className={`absolute left-0 top-1 h-[18px] w-[18px] rounded-full border-[3px] ${isDone ? "border-teal-700 bg-teal-600" : isNext ? "border-saffron-700 bg-saffron-500 ring-4 ring-saffron-200" : "border-stone-800 bg-white"}`} />
            <div className={`text-base font-semibold ${it.muted ? "text-stone-400" : ""}`}>
              {it.action && <span className="mr-1.5 inline-block w-5 text-center text-saffron-700" aria-hidden>{ACTION_LABEL[it.action]?.icon}</span>}
              {it.title}
            </div>
            {it.subtitle && <div className="text-sm text-stone-600">{it.subtitle}</div>}
          </li>
        );
      })}
    </ol>
  );
}

export function Section({ title, children, right }: { title: string; children: React.ReactNode; right?: React.ReactNode }) {
  return (
    <section className="card p-4">
      <div className="mb-3 flex items-center justify-between gap-2">
        <h2 className="text-lg font-bold">{title}</h2>
        {right}
      </div>
      {children}
    </section>
  );
}

export function LandmarkSelect({ value, onChange, label, includeLocation }: { value: string; onChange: (v: string) => void; label: string; includeLocation?: boolean }) {
  const { meta } = useApp();
  return (
    <label className="block">
      <span className="label">{label}</span>
      <select className="input mt-1" value={value} onChange={(e) => onChange(e.target.value)}>
        <option value="">Choose…</option>
        {includeLocation && <option value="__here">📍 My current location</option>}
        {meta?.landmarks?.map((l: any) => <option key={l.id} value={l.id}>{l.name}</option>)}
      </select>
    </label>
  );
}
