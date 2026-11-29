"use client";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { Section, StatusChip, useApp } from "./shared";

export default function AdminTab() {
  const { user, toast, refreshNetwork } = useApp();
  const [q, setQ] = useState<any>(null);
  const [routes, setRoutes] = useState<any[]>([]);
  const [audit, setAudit] = useState<any[]>([]);
  const isAdmin = user?.role === "admin";

  const load = async () => {
    if (!isAdmin) return;
    setQ(await api("/admin/moderation/queue"));
    setRoutes(await api("/routes/community"));
    setAudit(await api("/admin/audit"));
  };
  useEffect(() => { load().catch((e) => toast(e.message, "err")); }, [user?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!isAdmin) return <Section title="Administration"><p className="text-sm text-stone-600">Switch to the <b>Meera (admin)</b> demo user to moderate, suspend or restore routes.</p></Section>;

  async function act(id: string, path: string, body: any) {
    try { await api(`/admin/routes/${id}/${path}`, { body }); toast("Done."); refreshNetwork(); load(); } catch (e: any) { toast(e.message, "err"); }
  }
  async function reset() {
    await api("/admin/reset-demo", { method: "POST" }); toast("Demo data reset."); refreshNetwork(); load();
  }
  return (
    <div className="space-y-4">
      <Section title="Routes" right={<button className="chip bg-red-100 text-red-800" onClick={reset}>Reset demo data</button>}>
        <ul className="divide-y divide-stone-100">{routes.map((r) => (
          <li key={r.id} className="py-2 text-sm">
            <div className="flex justify-between gap-2"><b>{r.title}</b><StatusChip status={r.status} /></div>
            <div className="mt-1 flex gap-2">
              {r.status === "verified_active" && <button className="chip bg-red-100 text-red-800" onClick={() => act(r.id, "suspend", { decision: "suspend", reason: "admin review" })}>Suspend</button>}
              {["temporarily_unavailable", "disputed"].includes(r.status) && <button className="chip bg-teal-100 text-teal-800" onClick={() => act(r.id, "review", { decision: "restore", reason: "re-verify" })}>Restore & re-evaluate</button>}
              {r.status !== "rejected" && <button className="chip bg-stone-200" onClick={() => act(r.id, "review", { decision: "reject", reason: "admin" })}>Reject</button>}
            </div>
          </li>))}</ul>
      </Section>
      <Section title="Reports">
        {q?.reports?.length ? <ul className="space-y-1 text-sm">{q.reports.map((r: any) => <li key={r.id}>{r.type} by {r.reporter} · {r.status}{r.description ? ` · “${r.description}”` : ""}</li>)}</ul> : <p className="text-sm text-stone-500">No reports.</p>}
      </Section>
      <Section title="Audit log">
        <ul className="max-h-64 space-y-1 overflow-auto font-mono text-xs">{audit.map((a, i) => <li key={i}>{String(a.at).slice(11, 19)} {a.actor} {a.action} {a.entity}:{a.entity_id}</li>)}</ul>
      </Section>
    </div>
  );
}
