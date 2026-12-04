"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import VoiceInput, { Provider } from "./VoiceInput";
import { LandmarkSelect, Section, StatusChip, useApp } from "./shared";

const DEMO = "Sabzi mandi se Madhya Marg Stop tak e-rickshaw milta hai, Bus stand hote hue, 20 rupaye lagte hain, subah 7 se raat 9 baje tak, 10 minute wait";
const TYPE: Record<string, string> = { shared_auto: "🛺 Shared auto", e_rickshaw: "🛺 E-rickshaw", tempo: "🚐 Tempo", local_bus: "🚌 Local bus" };

export default function TransportTab() {
  const { meta, inputLang, setOverlays, toast, user } = useApp();
  const [from, setFrom] = useState("lm_shiv_mandir");
  const [to, setTo] = useState("lm_station");
  const [journey, setJourney] = useState<any>(null);
  const [services, setServices] = useState<any[]>([]);
  const [speech, setSpeech] = useState<{ text: string; provider: Provider }>({ text: "", provider: "typed_text" });
  const [parsed, setParsed] = useState<any>(null);
  const [fare, setFare] = useState<Record<string, string>>({});

  const load = () => api("/transport/services").then(setServices);
  useEffect(() => { load(); }, [user?.id]);

  async function search() {
    try {
      const r = await api("/transport/search", { body: { origin_landmark_id: from, destination_landmark_id: to } });
      setJourney(r);
      setOverlays({ transitLegs: r.journey.found ? r.journey.legs : [] });
    } catch (e: any) { toast(e.message, "err"); }
  }
  async function parse() { setParsed(await api("/transport/parse", { body: { text: speech.text } })); }
  async function save() {
    try {
      await api("/transport/contribute", { body: { text: speech.text, speech_provider: speech.provider, source_language: inputLang } });
      toast("Saved. Two other people need to confirm it before journeys use it."); setParsed(null); load();
    } catch (e: any) { toast(e.message, "err"); }
  }
  async function confirm(id: string, exists: boolean) {
    try {
      const r = await api(`/transport/services/${id}/confirm-fare`, { body: { exists, fare: fare[id] ? Number(fare[id]) : null } });
      toast(`Recorded. Status: ${r.status.replace(/_/g, " ")}`); load();
    } catch (e: any) { toast(e.message, "err"); }
  }

  const j = journey?.journey;
  return (
    <div className="space-y-4">
      <Section title="Local transport journey">
        <div className="grid grid-cols-2 gap-3">
          <LandmarkSelect label="From" value={from} onChange={setFrom} />
          <LandmarkSelect label="To" value={to} onChange={setTo} />
        </div>
        <button className="btn-teal mt-3 w-full" onClick={search}>Find walk + shared transport</button>
        {j && (j.found ? (
          <div className="mt-3 space-y-2">
            {j.legs.filter((l: any) => l.kind !== "alight").map((l: any, i: number) => (
              <div key={i} className={`rounded-xl p-3 text-sm ${l.kind === "ride" ? "bg-blue-50" : l.kind === "board" ? "bg-amber-50" : "bg-stone-50"}`}>
                <b>{l.kind === "walk" ? `🚶 Walk ${l.meters} m` : l.kind === "board" ? `Wait at ${l.stop} (~${l.wait} min reported)` : `${l.name.split(":")[0]} ${l.meters} m`}</b>
                <span className="float-right text-stone-500">{l.minutes} min*</span>
                {l.kind === "board" && l.fare_range && <div className="text-stone-600">Reported fare ₹{l.fare_range[0]}–{l.fare_range[1]} · pay the driver; no booking</div>}
              </div>
            ))}
            <div className="text-sm font-semibold">Total ~{j.total_minutes} min* · {j.transfers} transfers · fare {j.fare_range ? `₹${j.fare_range[0]}–${j.fare_range[1]}` : "none"} · walking only: ~{journey.walking_only.estimated_minutes} min*</div>
            <p className="text-xs text-stone-500">*{j.basis}</p>
          </div>
        ) : <p className="mt-3 text-sm text-stone-600">{j.reason}</p>)}
      </Section>

      <Section title="Tell us about a shared auto, e-rickshaw or tempo">
        <VoiceInput compact providers={meta?.providers} language={inputLang} value={speech} onChange={setSpeech} placeholder="Where does it go, which stops, fare, timings?" />
        <div className="mt-3 flex gap-2">
          <button className="btn-primary flex-1" disabled={!speech.text} onClick={parse}>Understand</button>
          <button className="btn-ghost" onClick={() => setSpeech({ text: DEMO, provider: "typed_text" })}>Demo text</button>
        </div>
        {parsed && (
          <div className="mt-3 space-y-2 rounded-xl bg-stone-50 p-3 text-sm">
            <div><b>{TYPE[parsed.transportation_type] || "Vehicle unknown"}</b></div>
            <div>Stops: {parsed.stops.map((s: any) => s.name).join(" → ") || "none"}</div>
            <div>Reported fare: {parsed.reported_fares.length ? parsed.reported_fares.map((f: number) => `₹${f}`).join(", ") : "unknown"} · Hours: {parsed.operating_window || "unknown"} · Wait: {parsed.reported_wait_minutes ? `${parsed.reported_wait_minutes} min` : "unknown"}</div>
            {parsed.clarification_questions.map((q: string) => <div key={q} className="text-violet-900">? {q}</div>)}
            <button className="btn-teal w-full" onClick={save}>Save service report</button>
          </div>
        )}
      </Section>

      <Section title="Services in the pilot area">
        <ul className="space-y-3">{services.map((s) => (
          <li key={s.id} className="rounded-xl border border-stone-200 p-3 text-sm">
            <div className="flex items-start justify-between gap-2"><b>{s.name}</b><StatusChip status={s.status} /></div>
            <div className="text-stone-600">Fare {s.fare.range ? `₹${s.fare.range[0]}–${s.fare.range[1]} (${s.fare.reports} reports, latest ${s.fare.latest})` : "unknown"} · {s.operating_window || "hours unknown"}{s.is_synthetic ? " · synthetic" : ""}</div>
            {s.status !== "verified_active" && (
              <div className="mt-2 flex gap-2">
                <input className="input py-1.5" placeholder="Fare you paid ₹" value={fare[s.id] || ""} onChange={(e) => setFare({ ...fare, [s.id]: e.target.value })} />
                <button className="btn-teal py-1.5 text-sm" onClick={() => confirm(s.id, true)}>I've used it</button>
                <button className="btn-ghost py-1.5 text-sm" onClick={() => confirm(s.id, false)}>Not running</button>
              </div>
            )}
          </li>))}</ul>
      </Section>
    </div>
  );
}
