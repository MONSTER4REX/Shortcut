"use client";
import { useState } from "react";
import { api } from "@/lib/api";
import { speak, stopSpeaking } from "@/lib/speech";
import VoiceInput, { Provider } from "./VoiceInput";
import { LandmarkSelect, MetroLine, MODE_LABEL, ModePicker, Section, useApp } from "./shared";

export default function FindTab() {
  const { meta, lang, inputLang, setOverlays, toast, startNav } = useApp();
  const [query, setQuery] = useState<{ text: string; provider: Provider }>({ text: "", provider: "typed_text" });
  const [origin, setOrigin] = useState("lm_shiv_mandir");
  const [dest, setDest] = useState("");
  const [mode, setMode] = useState("walking");
  const [result, setResult] = useState<any>(null);
  const [narration, setNarration] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [question, setQuestion] = useState<string | null>(null);

  async function understand() {
    try {
      const p = await api("/ai/parse-search", { body: { text: query.text, language: inputLang } });
      if (p.destination?.landmark_id) setDest(p.destination.landmark_id);
      if (p.origin?.landmark_id) setOrigin(p.origin.landmark_id);
      if (p.travel_mode) setMode(p.travel_mode);
      setQuestion(p.clarification_questions?.[0] || null);
      if (p.destination?.landmark_id) await search(p.destination.landmark_id, p.origin?.landmark_id || origin, p.travel_mode || mode);
    } catch (e: any) { toast(e.message, "err"); }
  }

  async function search(d = dest, o = origin, m = mode) {
    if (!d) return toast("Choose a destination", "err");
    setBusy(true);
    setNarration(null);
    try {
      const body: any = { destination_landmark_id: d, travel_mode: m };
      if (o === "__here") {
        const pos = await new Promise<GeolocationPosition>((res, rej) => navigator.geolocation.getCurrentPosition(res, rej, { enableHighAccuracy: true, timeout: 10000 }));
        body.origin_lat = pos.coords.latitude;
        body.origin_lng = pos.coords.longitude;
      } else body.origin_landmark_id = o;
      const r = await api("/routes/search", { body });
      setResult(r);
      setOverlays({ baseRoute: r.base_only?.geometry, hybridRoute: r.hybrid?.geometry, checkpoints: r.hybrid?.checkpoints });
    } catch (e: any) {
      toast(e.code === 1 ? "Location permission denied. Pick a landmark as the start instead." : e.message, "err");
    } finally { setBusy(false); }
  }

  async function listen(option: string) {
    const n = await api("/routes/narrate", { body: { plan_id: result.plan_id, option, language: lang } });
    setNarration(n);
    const s = speak(n.full_text, n.speech_lang);
    if (!s.ok) toast("This browser cannot speak; read the directions below.", "err");
  }

  const h = result?.hybrid, b = result?.base_only, cmp = result?.comparison;
  return (
    <div className="space-y-4">
      <Section title="Where would you like to go?">
        <VoiceInput compact providers={meta?.providers} language={inputLang} value={query} onChange={setQuery}
          placeholder="Mujhe market jana hai, koi chota rasta batao" />
        <div className="mt-3 flex gap-2">
          <button className="btn-primary flex-1" disabled={!query.text} onClick={understand}>Understand & search</button>
          <button className="btn-ghost" onClick={() => setQuery({ text: "Mujhe market jana hai, koi chota rasta batao", provider: "typed_text" })}>Example</button>
        </div>
        {question && <p className="mt-2 rounded-lg bg-violet-50 px-3 py-2 text-sm text-violet-900">{question}</p>}
      </Section>

      <Section title="Route options">
        <div className="grid grid-cols-2 gap-3">
          <LandmarkSelect label="From" value={origin} onChange={setOrigin} includeLocation />
          <LandmarkSelect label="To" value={dest} onChange={setDest} />
        </div>
        <div className="mt-3"><ModePicker value={mode} onChange={(m) => { setMode(m); if (dest) search(dest, origin, m); }} /></div>
        <button className="btn-teal mt-3 w-full" disabled={busy || !dest} onClick={() => search()}>{busy ? "Calculating…" : "Compare routes"}</button>
      </Section>

      {result && (
        <>
          <Section title="Comparison" right={<span className="chip bg-stone-100">{MODE_LABEL[mode].icon} {MODE_LABEL[mode].label}</span>}>
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-xl border-2 border-dashed border-slate-400 p-3">
                <div className="label">Conventional (base roads only)</div>
                {b?.found ? <><div className="text-2xl font-bold">{Math.round(b.distance_m)} m</div><div className="text-sm text-stone-600">~{b.estimated_minutes} min*</div></> : <div className="text-sm">{b?.reason}</div>}
              </div>
              <div className="rounded-xl border-2 border-saffron-500 bg-saffron-50 p-3">
                <div className="label text-saffron-700">Shortcut (base + verified community)</div>
                {h?.found ? <><div className="text-2xl font-bold">{Math.round(h.distance_m)} m</div><div className="text-sm text-stone-600">~{h.estimated_minutes} min*</div></> : <div className="text-sm">{h?.reason}</div>}
              </div>
            </div>
            {cmp && (cmp.hybrid_uses_community ? (
              <p className="mt-3 rounded-lg bg-teal-50 px-3 py-2 text-sm text-teal-900">
                Uses {Math.round(h.community_distance_m)} m of community-verified galli. Saves <b>{Math.round(cmp.distance_saved_m)} m ({cmp.distance_saved_pct}%)</b>, about {cmp.minutes_saved_estimate} min*.
              </p>
            ) : (
              <p className="mt-3 rounded-lg bg-stone-100 px-3 py-2 text-sm text-stone-700">
                No verified community connection helps for {MODE_LABEL[mode].label.toLowerCase()} on this trip.
                {h?.excluded?.filter((e: any) => e.community_segments.length).map((e: any) => (
                  <span key={e.reason} className="block text-xs text-stone-500">Excluded by routing: {e.community_segments.join(", ")} ({e.reason.replace(/_/g, " ")})</span>
                ))}
              </p>
            ))}
            <p className="mt-2 text-xs text-stone-500">Distances are computed on the pilot graph. *Minutes are model estimates ({h?.estimate_basis}).</p>
          </Section>

          {h?.found && (
            <Section title="Checkpoints">
              <MetroLine items={h.checkpoints.map((c: any) => ({
                sequence: c.sequence, title: c.landmark, action: c.action, community: c.via_community,
                subtitle: c.action === "start" ? `Take ${c.next_road}` : `${c.distance_from_previous_m} m${c.next_road ? ` · then ${c.next_road}` : ""}`,
              }))} />
              <div className="grid grid-cols-2 gap-2">
                <button className="btn-ghost" onClick={() => listen("hybrid")}>🔊 Listen to directions</button>
                <button className="btn-primary" onClick={() => startNav(result.plan_id, "hybrid")}>▶ Start navigation</button>
              </div>
              {b?.found && <button className="mt-2 w-full text-sm font-semibold text-stone-600 underline" onClick={() => startNav(result.plan_id, "base_only")}>Navigate the conventional route instead</button>}
            </Section>
          )}

          {narration && (
            <Section title={`Directions · ${meta?.languages?.[narration.language]}`} right={<button className="chip bg-stone-100" onClick={stopSpeaking}>■ Stop</button>}>
              <ol className="list-decimal space-y-1 pl-5 text-base">{narration.lines.map((l: any) => <li key={l.sequence}>{l.text}</li>)}</ol>
              {narration.notes.map((n: string) => <p key={n} className="mt-2 text-sm text-stone-600">{n}</p>)}
              <p className="mt-2 text-xs text-stone-400">Rendered with {narration.renderer}. Spoken by your browser&apos;s {narration.speech_lang} voice if installed.</p>
            </Section>
          )}
        </>
      )}
    </div>
  );
}
