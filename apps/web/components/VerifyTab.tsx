"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { speak } from "@/lib/speech";
import { MetroLine, MODE_LABEL, Section, StatusChip, useApp } from "./shared";

const REPORTS = [
  ["closure", "Closed / blocked"], ["changed_access", "Access changed"], ["wrong_instructions", "Wrong instructions"],
  ["missing_landmark", "Landmark missing"], ["incompatible_mode", "Vehicle can't pass"], ["private_or_unsafe", "Private or unsafe"],
  ["misleading", "Misleading"],
];

export default function VerifyTab({ exploreOnly }: { exploreOnly?: boolean }) {
  const { user, lang, setOverlays, refreshNetwork, toast } = useApp();
  const [routes, setRoutes] = useState<any[]>([]);
  const [sel, setSel] = useState<any>(null);
  const [form, setForm] = useState<any>({ geometry_correct: true, public_access: true, accessibility: {} });
  const [rep, setRep] = useState({ type: "closure", text: "" });

  const load = async () => {
    const all = await api("/routes/community");
    setRoutes(exploreOnly ? all.filter((r: any) => r.status === "verified_active") : all);
    if (sel) setSel(all.find((r: any) => r.id === sel.id) || null);
  };
  useEffect(() => { load().catch(() => {}); }, [user?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (sel) setOverlays({ candidates: sel.new_connections.map((c: any) => c.geometry),
      checkpoints: sel.checkpoints.filter((c: any) => c.lat).map((c: any) => ({ lat: c.lat, lng: c.lng, sequence: c.sequence })) });
  }, [sel]); // eslint-disable-line react-hooks/exhaustive-deps

  async function submit() {
    try {
      const r = await api("/verification/confirm", { body: { route_id: sel.id, ...form } });
      setSel(r.route); toast(r.route.status === "verified_active" ? "Published: the connection is now part of the routing graph." : "Confirmation recorded.");
      refreshNetwork(); load();
    } catch (e: any) { toast(e.message, "err"); }
  }
  async function report() {
    try {
      const r = await api("/verification/report-conflict", { body: { route_id: sel.id, report_type: rep.type, description: rep.text } });
      toast(r.outcome === "temporarily_unavailable" ? "Two independent closure reports: the connection is suspended from routing." : "Report sent to moderation.");
      refreshNetwork(); load();
    } catch (e: any) { toast(e.message, "err"); }
  }
  async function listen() {
    const n = await api("/routes/narrate", { body: { route_id: sel.id, language: lang } });
    speak(n.full_text, n.speech_lang);
    toast(n.full_text);
  }

  const v = sel?.verification;
  const canVerify = sel && !sel.is_mine && ["pending_community_verification", "verified_active", "disputed"].includes(sel.status);
  return (
    <div className="space-y-4">
      <Section title={exploreOnly ? "Verified community routes nearby" : "Community verification"}>
        {!exploreOnly && <p className="mb-2 text-sm text-stone-600">Confirm only what you have seen yourself. You are <b>{user?.display_name}</b>.</p>}
        {routes.length === 0 ? <p className="text-sm text-stone-500">No routes yet. Contribute one first.</p> : (
          <ul className="divide-y divide-stone-100">{routes.map((r) => (
            <li key={r.id}><button onClick={() => setSel(r)} className={`flex w-full items-center justify-between gap-2 py-2 text-left ${sel?.id === r.id ? "font-bold" : ""}`}>
              <span className="text-sm">{r.title}<span className="block text-xs font-normal text-stone-500">by {r.contributor} · {r.verified_modes.map((m: string) => MODE_LABEL[m].icon).join(" ")}</span></span>
              <StatusChip status={r.status} /></button></li>))}</ul>
        )}
      </Section>

      {sel && (
        <Section title={sel.title} right={<StatusChip status={sel.status} />}>
          {sel.description && <blockquote className="mb-3 border-l-4 border-saffron-400 pl-3 text-sm italic text-stone-700">“{sel.description}”<span className="mt-1 block not-italic text-xs text-stone-500">Source language {sel.source_language} · speech: {sel.speech_provider} · extraction: {sel.extractor}</span></blockquote>}
          <MetroLine items={sel.checkpoints.map((c: any) => ({ sequence: c.sequence, action: c.maneuver_type, title: c.name, subtitle: c.geographical_confidence.replace(/_/g, " ") }))} />
          <button className="btn-ghost mb-3 w-full" onClick={listen}>🔊 Listen in my language</button>
          {v && (
            <div className="mb-3 rounded-xl bg-stone-50 p-3 text-sm">
              <div className="label mb-1">Verification (deterministic rules, no AI score)</div>
              <div>Geometry: {v.geometry.yes} yes / {v.geometry.no} no · Public access: {v.public_access.yes} yes / {v.public_access.no} no</div>
              <div className="mt-1 flex flex-wrap gap-1">{Object.entries(v.modes).map(([m, s]: any) => (
                <span key={m} className={`chip ${s.state === "verified_allowed" ? "bg-teal-100 text-teal-800" : s.state === "disputed" ? "bg-red-100 text-red-800" : "bg-stone-200 text-stone-600"}`}>
                  {MODE_LABEL[m].icon} {s.state.replace(/_/g, " ")} ({s.allowed_by}✓ {s.denied_by}✗)</span>))}</div>
              {v.blockers.length > 0 && <ul className="mt-2 list-disc pl-5 text-stone-600">{v.blockers.map((b: string) => <li key={b}>{b}</li>)}</ul>}
            </div>
          )}

          {!exploreOnly && (canVerify ? (
            <div className="space-y-3 rounded-xl border border-stone-200 p-3">
              <div className="font-semibold">Your on-site confirmation</div>
              <YesNo label="The line on the map matches the real lane" value={form.geometry_correct} onChange={(x) => setForm({ ...form, geometry_correct: x })} />
              <YesNo label="It is a public way (not private, gated or unsafe)" value={form.public_access} onChange={(x) => setForm({ ...form, public_access: x })} />
              <div className="grid grid-cols-2 gap-2">
                {Object.keys(MODE_LABEL).map((m) => (
                  <label key={m} className="text-sm"><span className="label">{MODE_LABEL[m].icon} {MODE_LABEL[m].label}</span>
                    <select className="input mt-1 py-2" value={form.accessibility[m] || "unknown"} onChange={(e) => setForm({ ...form, accessibility: { ...form.accessibility, [m]: e.target.value } })}>
                      <option value="unknown">Not sure</option><option value="allowed">Can pass</option><option value="not_allowed">Cannot pass</option>
                    </select></label>))}
              </div>
              <button className="btn-teal w-full" onClick={submit}>Submit confirmation</button>
            </div>
          ) : sel.is_mine ? <p className="text-sm text-stone-500">You contributed this route, so you cannot verify it. Switch user.</p> : null)}

          {sel.status === "verified_active" && (
            <div className="mt-3 space-y-2 rounded-xl border border-red-200 p-3">
              <div className="font-semibold text-red-900">Report a problem</div>
              <select className="input py-2" value={rep.type} onChange={(e) => setRep({ ...rep, type: e.target.value })}>{REPORTS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
              <input className="input py-2" placeholder="What did you see? (optional)" value={rep.text} onChange={(e) => setRep({ ...rep, text: e.target.value })} />
              <button className="btn w-full bg-red-600 text-white" onClick={report}>Send report</button>
            </div>
          )}
        </Section>
      )}
    </div>
  );
}

function YesNo({ label, value, onChange }: { label: string; value: boolean | null; onChange: (v: boolean) => void }) {
  return (
    <div className="flex items-center justify-between gap-2 text-sm">
      <span>{label}</span>
      <div className="flex shrink-0 gap-1">
        <button className={`chip border ${value === true ? "border-teal-700 bg-teal-100" : "border-stone-200"}`} onClick={() => onChange(true)}>Yes</button>
        <button className={`chip border ${value === false ? "border-red-700 bg-red-100" : "border-stone-200"}`} onClick={() => onChange(false)}>No</button>
      </div>
    </div>
  );
}
