"use client";
import dynamic from "next/dynamic";
import { useCallback, useEffect, useState } from "react";
import { api, setApiUser } from "@/lib/api";
import type { Overlays } from "@/components/MapView";
import { AppCtx, Section } from "@/components/shared";
import FindTab from "@/components/FindTab";
import ContributeTab from "@/components/ContributeTab";
import VerifyTab from "@/components/VerifyTab";
import TransportTab from "@/components/TransportTab";
import AdminTab from "@/components/AdminTab";
import NavPanel from "@/components/NavPanel";

const MapView = dynamic(() => import("@/components/MapView"), { ssr: false, loading: () => <div className="h-full w-full animate-pulse bg-stone-200" /> });

const TABS = [
  { id: "home", icon: "🏠", label: "Home" },
  { id: "find", icon: "🧭", label: "Find" },
  { id: "contribute", icon: "🎙️", label: "Contribute" },
  { id: "verify", icon: "✅", label: "Verify" },
  { id: "transport", icon: "🛺", label: "Transport" },
  { id: "more", icon: "☰", label: "More" },
];

export default function Page() {
  const [meta, setMeta] = useState<any>(null);
  const [network, setNetwork] = useState<any>(null);
  const [userId, setUserId] = useState("u_rahul");
  const [lang, setLang] = useState("hi");
  const [inputLang, setInputLang] = useState("hi");
  const [tab, setTab] = useState("home");
  const [overlays, setOverlays] = useState<Overlays>({});
  const [toasts, setToasts] = useState<{ id: number; msg: string; kind: string }[]>([]);
  const [nav, setNav] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  const toast = useCallback((msg: string, kind: "ok" | "err" = "ok") => {
    const id = Date.now() + Math.random();
    setToasts((t) => [...t, { id, msg, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 6000);
  }, []);
  const refreshNetwork = useCallback(async () => setNetwork(await api("/map/network")), []);

  useEffect(() => {
    api("/meta").then(setMeta).catch((e) => setError(`Cannot reach the Shortcut API: ${e.message}`));
    refreshNetwork().catch(() => {});
  }, [refreshNetwork]);
  useEffect(() => { setApiUser(userId); }, [userId]);

  const user = meta?.users?.find((u: any) => u.id === userId);
  const switchUser = (id: string) => {
    setApiUser(id);
    setUserId(id);
    const u = meta?.users?.find((x: any) => x.id === id);
    if (u) setLang(u.preferred_language);
    setNav(null);
  };
  const startNav = async (planId: string, option: string) => {
    try {
      const s = await api("/navigation/start", { body: { plan_id: planId, option, language: lang } });
      setNav(s);
      setOverlays({ hybridRoute: s.route.geometry, checkpoints: s.route.checkpoints.map((c: any, i: number) => ({ ...c, next: i === 1 })) });
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (e: any) { toast(e.message, "err"); }
  };
  const goto = (t: string) => { setTab(t); setOverlays({}); window.scrollTo({ top: 0 }); };

  const ctx = { meta, user: user && { ...user, display_name: user.name }, lang, inputLang, setOverlays, refreshNetwork, toast, startNav, goto };
  return (
    <AppCtx.Provider value={ctx}>
      <div className="mx-auto flex min-h-screen max-w-md flex-col bg-[#faf7f2] pb-24 shadow-xl">
        <header className="sticky top-0 z-20 bg-saffron-600 px-4 pb-2 pt-3 text-white">
          <div className="flex items-center justify-between gap-2">
            <div>
              <div className="text-xl font-extrabold tracking-tight">Shortcut</div>
              <div className="text-[11px] leading-tight opacity-90">The routes that maps miss, by voice</div>
            </div>
            <select aria-label="Demo user" className="max-w-[48%] rounded-lg bg-white/15 px-2 py-1.5 text-sm font-semibold text-white" value={userId} onChange={(e) => switchUser(e.target.value)}>
              {meta?.users?.map((u: any) => <option key={u.id} value={u.id} className="text-ink">{u.name}</option>)}
            </select>
          </div>
          <div className="mt-2 grid grid-cols-2 gap-2 text-xs">
            <label className="flex items-center gap-1">🎙️ I speak
              <select className="flex-1 rounded bg-white/15 px-1 py-1" value={inputLang} onChange={(e) => setInputLang(e.target.value)}>
                {meta && Object.entries(meta.languages).map(([k, v]: any) => <option key={k} value={k} className="text-ink">{v}</option>)}
              </select></label>
            <label className="flex items-center gap-1">🔊 Guide me in
              <select className="flex-1 rounded bg-white/15 px-1 py-1" value={lang} onChange={(e) => setLang(e.target.value)}>
                {meta && Object.entries(meta.languages).map(([k, v]: any) => <option key={k} value={k} className="text-ink">{v}</option>)}
              </select></label>
          </div>
        </header>
        <div className="bg-amber-100 px-4 py-1.5 text-[11px] font-semibold leading-snug text-amber-900" role="note">
          SIMULATED DEMO ON REAL STREETS. Base roads are real OpenStreetMap streets near Mani Majra, Chandigarh; a few real lanes are held back for the demo. Landmark names, access and GPS walks are simulated. Not travel guidance.
        </div>
        {error && <div className="m-4 rounded-xl bg-red-100 p-3 text-sm text-red-900">{error}</div>}

        <div className="relative h-[36vh] min-h-[240px] w-full">
          {meta && <MapView center={meta.map_center} network={network} overlays={overlays} />}
          <div className="pointer-events-none absolute bottom-2 left-2 flex flex-wrap gap-1 text-[10px] font-semibold">
            <span className="rounded bg-white/90 px-1.5 py-0.5"><span className="mr-1 inline-block h-1 w-3 bg-stone-600 align-middle" />Base road</span>
            <span className="rounded bg-white/90 px-1.5 py-0.5"><span className="mr-1 inline-block h-1 w-3 bg-teal-600 align-middle" />Verified community</span>
            <span className="rounded bg-white/90 px-1.5 py-0.5"><span className="mr-1 inline-block h-1 w-3 bg-amber-500 align-middle" />Candidate</span>
            <span className="rounded bg-white/90 px-1.5 py-0.5"><span className="mr-1 inline-block h-1 w-3 bg-saffron-600 align-middle" />Your route</span>
          </div>
        </div>

        <main className="space-y-4 p-4">
          {nav && <NavPanel key={nav.session_id} session={nav} onClose={() => setNav(null)}
            onPosition={(p, route, v) => setOverlays({ hybridRoute: route.geometry, position: p,
              checkpoints: route.checkpoints.map((c: any) => ({ ...c, done: v.completed.includes(c.sequence), next: v.next_checkpoint === c.sequence })) })} />}
          {tab === "home" && <Home meta={meta} goto={goto} />}
          {tab === "find" && <FindTab />}
          {tab === "contribute" && <ContributeTab />}
          {tab === "verify" && <VerifyTab />}
          {tab === "transport" && <TransportTab />}
          {tab === "more" && (<><VerifyTab exploreOnly /><AdminTab /><About meta={meta} /></>)}
        </main>

        <nav className="fixed bottom-0 left-1/2 z-30 grid w-full max-w-md -translate-x-1/2 grid-cols-6 border-t border-stone-200 bg-white" aria-label="Main">
          {TABS.map((t) => (
            <button key={t.id} onClick={() => goto(t.id)} aria-current={tab === t.id ? "page" : undefined}
              className={`flex flex-col items-center py-2 text-[11px] font-semibold ${tab === t.id ? "text-saffron-700" : "text-stone-500"}`}>
              <span className="text-xl" aria-hidden>{t.icon}</span>{t.label}
            </button>
          ))}
        </nav>
        <div className="fixed left-1/2 top-24 z-40 w-[92%] max-w-sm -translate-x-1/2 space-y-2" aria-live="polite">
          {toasts.map((t) => <div key={t.id} className={`rounded-xl px-4 py-3 text-sm font-semibold shadow-lg ${t.kind === "err" ? "bg-red-700 text-white" : "bg-ink text-white"}`}>{t.msg}</div>)}
        </div>
      </div>
    </AppCtx.Provider>
  );
}

function Home({ meta, goto }: { meta: any; goto: (t: string) => void }) {
  const cards = [
    { id: "find", icon: "🧭", title: "Find a Route", text: "Ask by voice. Compare normal roads with verified local shortcuts." },
    { id: "contribute", icon: "🎙️", title: "Contribute a Route", text: "Describe a galli or shortcut in your own words." },
    { id: "more", icon: "📍", title: "Explore Nearby", text: "Verified community connections around you." },
    { id: "transport", icon: "🛺", title: "Local Transport", text: "Shared autos, e-rickshaws and tempos with reported fares." },
  ];
  const p = meta?.providers;
  return (
    <div className="space-y-4">
      <button onClick={() => goto("contribute")} className="card flex w-full items-center gap-4 p-4 text-left">
        <span className="flex h-20 w-20 shrink-0 items-center justify-center rounded-full bg-saffron-600 text-4xl text-white shadow-lg">🎙️</span>
        <span><span className="block text-lg font-bold leading-snug">Know a shortcut that maps miss?</span><span className="text-sm text-stone-600">Tap and speak in Hindi, Punjabi, English or Hinglish.</span></span>
      </button>
      <div className="grid grid-cols-2 gap-3">
        {cards.map((c) => (
          <button key={c.id} onClick={() => goto(c.id)} className="card p-4 text-left">
            <div className="text-3xl" aria-hidden>{c.icon}</div>
            <div className="mt-1 font-bold">{c.title}</div>
            <div className="text-xs text-stone-600">{c.text}</div>
          </button>
        ))}
      </div>
      <Section title="Try the demo story">
        <ol className="list-decimal space-y-1 pl-5 text-sm text-stone-700">
          <li>As <b>Rahul</b>, Find: Shiv Mandir → Main Market. Base roads only go round the block (about 410 m).</li>
          <li>As <b>Priya</b>, Contribute the galli by voice (or Demo: galli), answer “which temple?”, confirm, attach the simulated trace.</li>
          <li>As <b>Arjun</b> and <b>Simran</b>, Verify it. It joins the routing graph.</li>
          <li>As <b>Rahul</b>, search again: walking and bike now use the galli (about 250 m), car does not. Listen in another language and play the simulated navigation.</li>
          <li>Report a closure twice: the next search drops the galli.</li>
          <li>Second story: as <b>Priya</b>, Contribute with <b>Demo: tirchi sadak</b> (a slanted lane from Gupta Dairy to Hanuman Mandir), verify it with every vehicle allowed, then Find Sabzi Mandi → Hanuman Mandir: every mode, car included, drops from about 740 m to about 330 m.</li>
        </ol>
      </Section>
      <Section title="Services in use">
        <ul className="space-y-1 text-sm">
          <li>Speech: Sarvam (validated live) · <b>{p?.sarvam?.message}</b></li>
          <li>Optional: Wispr Flow · <b>{p?.wispr_flow?.message}</b></li>
          <li>Fallbacks: browser speech and typing, always available</li>
          <li>Extraction: <b>{p?.llm_extraction?.message}</b></li>
          <li>Database: <b>{meta?.database}</b> · Routing: NetworkX A* on base + verified community graph</li>
        </ul>
      </Section>
    </div>
  );
}

function About({ meta }: { meta: any }) {
  return (
    <Section title="About this prototype">
      <p className="text-sm text-stone-700">{meta?.synthetic_notice}</p>
      <p className="mt-2 text-sm text-stone-700">Shortcut builds its own graph of verified public connections. It never claims to change Google Maps routing and never routes through private, closed or unverified ways. Identity is a demo persona switcher, not real login.</p>
      <p className="mt-2 text-xs text-stone-500">Basemap © OpenStreetMap contributors (ODbL). API docs at http://localhost:8000/docs when running with Docker.</p>
    </Section>
  );
}
