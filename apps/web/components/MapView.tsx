"use client";
import { useEffect, useRef } from "react";
import type { Map as MLMap, GeoJSONSource } from "maplibre-gl";

type Line = { type: "LineString"; coordinates: number[][] } | null | undefined;
export type Overlays = {
  baseRoute?: Line;
  hybridRoute?: Line;
  candidates?: Line[];
  trace?: Line;
  position?: { lat: number; lng: number; accuracy?: number } | null;
  checkpoints?: { lat: number; lng: number; sequence: number; done?: boolean; next?: boolean }[];
  transitLegs?: { kind: string; geometry: number[][] }[];
};

const EMPTY = { type: "FeatureCollection", features: [] } as any;
const fc = (features: any[]) => ({ type: "FeatureCollection", features });
const line = (g: Line, props: any = {}) => (g && g.coordinates?.length > 1 ? [{ type: "Feature", geometry: g, properties: props }] : []);

export default function MapView({ center, network, overlays }: { center: { lat: number; lng: number }; network: any; overlays: Overlays }) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MLMap | null>(null);
  const ready = useRef(false);
  const latest = useRef({ network, overlays });
  latest.current = { network, overlays };

  useEffect(() => {
    let cancelled = false;
    import("maplibre-gl").then(({ default: maplibregl }) => {
      if (cancelled || !el.current) return;
      const m = new maplibregl.Map({
        container: el.current,
        center: [center.lng, center.lat],
        zoom: 15.6,
        attributionControl: false,
        style: {
          version: 8,
          glyphs: "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf",
          sources: {
            osm: {
              type: "raster",
              tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
              tileSize: 256,
              attribution: "© OpenStreetMap contributors",
              maxzoom: 19,
            },
          },
          layers: [
            { id: "bg", type: "background", paint: { "background-color": "#efe9df" } },
            { id: "osm", type: "raster", source: "osm", paint: { "raster-opacity": 0.45, "raster-saturation": -0.6 } },
          ],
        },
      });
      m.addControl(new maplibregl.AttributionControl({ compact: true }));
      m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
      m.on("load", () => {
        for (const id of ["network", "landmarks", "base", "hybrid", "cand", "trace", "pos", "cps", "transit"]) m.addSource(id, { type: "geojson", data: EMPTY });
        m.addLayer({
          id: "net-private", type: "line", source: "network", filter: ["!=", ["get", "public_access"], "public"],
          paint: { "line-color": "#a8a29e", "line-width": 3, "line-dasharray": [1, 1.5] },
        });
        m.addLayer({
          id: "net-base", type: "line", source: "network",
          filter: ["all", ["==", ["get", "source_type"], "base"], ["==", ["get", "public_access"], "public"]],
          paint: { "line-color": "#57534e", "line-width": 4, "line-opacity": 0.75 },
        });
        const commColor: any = ["match", ["get", "status"], "active", "#0d9488", "candidate", "#f59e0b", "suspended", "#dc2626", "disputed", "#dc2626", "#a8a29e"];
        m.addLayer({
          id: "net-community", type: "line", source: "network",
          filter: ["all", ["==", ["get", "source_type"], "community"], ["==", ["get", "status"], "active"]],
          paint: { "line-color": commColor, "line-width": 5 },
        });
        m.addLayer({
          id: "net-community-pending", type: "line", source: "network",
          filter: ["all", ["==", ["get", "source_type"], "community"], ["!=", ["get", "status"], "active"]],
          paint: { "line-color": commColor, "line-width": 5, "line-dasharray": [2, 1.2] },
        });
        m.addLayer({ id: "trace", type: "line", source: "trace", paint: { "line-color": "#7c3aed", "line-width": 2, "line-opacity": 0.8 } });
        m.addLayer({ id: "cand", type: "line", source: "cand", paint: { "line-color": "#f59e0b", "line-width": 7, "line-opacity": 0.5 } });
        m.addLayer({ id: "base", type: "line", source: "base", paint: { "line-color": "#334155", "line-width": 7, "line-opacity": 0.55, "line-dasharray": [1.5, 1] } });
        m.addLayer({ id: "hybrid", type: "line", source: "hybrid", paint: { "line-color": "#ea580c", "line-width": 6 } });
        m.addLayer({ id: "transit-ride", type: "line", source: "transit", filter: ["==", ["get", "kind"], "ride"], paint: { "line-color": "#2563eb", "line-width": 6 } });
        m.addLayer({ id: "transit-walk", type: "line", source: "transit", filter: ["!=", ["get", "kind"], "ride"], paint: { "line-color": "#ea580c", "line-width": 5, "line-dasharray": [1, 1] } });
        m.addLayer({
          id: "cps", type: "circle", source: "cps",
          paint: {
            "circle-radius": ["case", ["get", "next"], 9, 7],
            "circle-color": ["case", ["get", "done"], "#0d9488", ["get", "next"], "#ea580c", "#ffffff"],
            "circle-stroke-color": "#1c1917", "circle-stroke-width": 2,
          },
        });
        m.addLayer({ id: "lm", type: "circle", source: "landmarks", paint: { "circle-radius": 5, "circle-color": "#7c2d12", "circle-stroke-color": "#fff", "circle-stroke-width": 2 } });
        m.addLayer({
          id: "lm-label", type: "symbol", source: "landmarks",
          layout: { "text-field": ["get", "name"], "text-size": 12, "text-offset": [0, 1.1], "text-anchor": "top", "text-font": ["Open Sans Semibold"] },
          paint: { "text-color": "#431407", "text-halo-color": "#fff", "text-halo-width": 1.5 },
        });
        m.addLayer({ id: "pos-acc", type: "circle", source: "pos", paint: { "circle-radius": ["get", "r"], "circle-color": "#2563eb", "circle-opacity": 0.15 } });
        m.addLayer({ id: "pos", type: "circle", source: "pos", paint: { "circle-radius": 7, "circle-color": "#2563eb", "circle-stroke-color": "#fff", "circle-stroke-width": 3 } });
        ready.current = true;
        apply(m);
      });
      map.current = m;
    });
    return () => {
      cancelled = true;
      map.current?.remove();
      map.current = null;
      ready.current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const fitted = useRef(false);
  function apply(m: MLMap) {
    const { network, overlays: o } = latest.current;
    // frame the demo landmarks near the centre; far transport stops stay reachable by panning
    const near = (c: number[]) => Math.abs(c[0] - center.lng) < 0.008 && Math.abs(c[1] - center.lat) < 0.006;
    const pts = (network?.landmarks?.features || []).map((f: any) => f.geometry.coordinates).filter(near);
    if (!fitted.current && pts.length) {
      const xs = pts.map((c: number[]) => c[0]), ys = pts.map((c: number[]) => c[1]);
      m.fitBounds([[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]], { padding: 40, maxZoom: 17, duration: 0 });
      fitted.current = true;
    }
    const set = (id: string, data: any) => (m.getSource(id) as GeoJSONSource | undefined)?.setData(data);
    set("network", network?.segments || EMPTY);
    set("landmarks", network?.landmarks || EMPTY);
    set("base", fc(line(o.baseRoute)));
    set("hybrid", fc(line(o.hybridRoute)));
    set("cand", fc((o.candidates || []).flatMap((c) => line(c))));
    set("trace", fc(line(o.trace)));
    set("transit", fc((o.transitLegs || []).filter((l) => l.geometry?.length > 1).map((l) => ({ type: "Feature", geometry: { type: "LineString", coordinates: l.geometry }, properties: { kind: l.kind } }))));
    set("cps", fc((o.checkpoints || []).filter((c) => c.lat != null).map((c) => ({ type: "Feature", geometry: { type: "Point", coordinates: [c.lng, c.lat] }, properties: { done: !!c.done, next: !!c.next } }))));
    const p = o.position;
    const mPerPx = 156543.03 * Math.cos((center.lat * Math.PI) / 180) / Math.pow(2, m.getZoom());
    set("pos", fc(p ? [{ type: "Feature", geometry: { type: "Point", coordinates: [p.lng, p.lat] }, properties: { r: Math.min(80, (p.accuracy || 5) / mPerPx) } }] : []));
  }

  useEffect(() => {
    if (map.current && ready.current) apply(map.current);
  });

  return <div ref={el} className="h-full w-full" aria-label="Map of the demo area on real OpenStreetMap streets" role="region" />;
}
