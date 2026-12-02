import { useCallback, useEffect, useRef, useState } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { AnswerCard } from "./AnswerCard";
import { PaidCard } from "./PaidCard";
import { STATUS, useLang, useT } from "./i18n";
import { api, atFor, query, type Answer, type PaidPlace, type Preset, type Status, type UserClass } from "./lib";

maplibregl.setWorkerUrl(new URL("/maplibre/maplibre-gl-worker.mjs", location.origin).href);

const STYLE = "https://tiles.openfreemap.org/styles/positron"; // ADR 6
const START: [number, number] = [-73.5794, 45.5236]; // Plateau-Mont-Royal
const MIN_ZOOM = 15;
const BOUNDS: [[number, number], [number, number]] = [[-74.1, 45.35], [-73.4, 45.75]];

// Line colours (also the legend). Dark enough to read on the light base map.
export const COLOURS: Record<Status, string> = {
  allowed: "#14804f", limited: "#c27a00", paid: "#b35c00",
  no_parking: "#c8243a", no_stopping: "#8f0f2a", reserved: "#7a3db8",
  unknown: "#5f6670", no_signs: "#a3a9b0",
};
const ORDER: Status[] = ["allowed", "limited", "paid", "no_parking", "no_stopping", "reserved", "unknown", "no_signs"];

type FC = GeoJSON.FeatureCollection & { truncated?: boolean };
const EMPTY: FC = { type: "FeatureCollection", features: [] };
const PAID_MIN_ZOOM = 16;
// Paid spaces: amber when paid at the chosen time, green when free, red when banned.
const PAID_COLOURS = { paid: "#b35c00", free: "#14804f", banned: "#c8243a" };

export default function MapPage() {
  const lang = useLang();
  const t = useT();
  const box = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const [preset, setPreset] = useState<Preset>("now");
  const [custom, setCustom] = useState("");
  const [users, setUsers] = useState<UserClass[]>([]);
  const [zoom, setZoom] = useState(0);
  const zoomOk = zoom >= MIN_ZOOM;
  const [truncated, setTruncated] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [spot, setSpot] = useState<{ sides: Answer[]; lngLat: [number, number] } | null>(null);
  const [nearby, setNearby] = useState<Answer[] | null>(null);
  const [hours, setHours] = useState(2);
  const [showPaid, setShowPaid] = useState(false);
  const [paidPick, setPaidPick] = useState<PaidPlace | null>(null);
  const paidById = useRef(new Map<string, PaidPlace>());
  const at = atFor(preset, custom);
  const state = useRef({ at, users, showPaid });
  state.current = { at, users, showPaid };

  // --- the curb layer for the visible box ------------------------------------------------------
  const refresh = useCallback(async () => {
    const map = mapRef.current;
    if (!map) return;
    const ok = map.getZoom() >= MIN_ZOOM;
    setZoom(map.getZoom());
    const src = map.getSource("curbs") as maplibregl.GeoJSONSource | undefined;
    const paidSrc = map.getSource("paid") as maplibregl.GeoJSONSource | undefined;
    if (!ok || !src) { src?.setData(EMPTY); paidSrc?.setData(EMPTY); return; }
    const b = map.getBounds();
    const bbox = [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map((x) => x.toFixed(5)).join(",");
    setBusy(true);
    try {
      const wantPaid = state.current.showPaid && map.getZoom() >= PAID_MIN_ZOOM;
      const [fc, paid] = await Promise.all([
        api<FC>(`/api/stretches${query({ bbox, at: state.current.at, user: state.current.users })}`),
        wantPaid ? api<FC>(`/api/paid${query({ bbox, at: state.current.at })}`) : Promise.resolve(EMPTY),
      ]);
      src.setData(fc);
      paidById.current = new Map(paid.features.map((f) => [String(f.id), f.properties as PaidPlace]));
      paidSrc?.setData({
        ...paid,
        features: paid.features.map((f) => {
          const p = f.properties as PaidPlace;
          return { ...f, properties: { id: p.id, k: p.banned_now ? "banned" : p.paid_now ? "paid" : "free" } };
        }),
      });
      setTruncated(Boolean(fc.truncated));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }, []);

  const ask = useCallback(async (lng: number, lat: number) => {
    setNearby(null);
    setPaidPick(null);
    try {
      const r = await api<{ sides: Answer[] }>(`/api/spot${query({ lon: lng.toFixed(6), lat: lat.toFixed(6), at: state.current.at, user: state.current.users })}`);
      setSpot({ sides: r.sides, lngLat: [lng, lat] });
      const src = mapRef.current?.getSource("picked") as maplibregl.GeoJSONSource | undefined;
      src?.setData({
        type: "FeatureCollection",
        features: r.sides.filter((s) => s.geometry).map((s) => ({ type: "Feature", properties: {}, geometry: s.geometry! })),
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    if (!box.current) return;
    const map = new maplibregl.Map({
      container: box.current, style: STYLE, center: START, zoom: 16.2, maxBounds: BOUNDS, attributionControl: false,
    });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "bottom-right");
    map.addControl(new maplibregl.AttributionControl({ compact: true, customAttribution: "Ville de Montréal (CC BY 4.0)" }), "bottom-left");
    map.on("load", () => {
      map.addSource("curbs", { type: "geojson", data: EMPTY });
      map.addSource("picked", { type: "geojson", data: EMPTY });
      map.addSource("paid", { type: "geojson", data: EMPTY });
      map.addLayer({
        id: "picked", type: "line", source: "picked",
        paint: { "line-color": "#111", "line-width": ["interpolate", ["linear"], ["zoom"], 15, 9, 19, 18], "line-opacity": 0.25 },
        layout: { "line-cap": "round" },
      });
      map.addLayer({
        id: "curbs", type: "line", source: "curbs",
        layout: { "line-cap": "round" },
        paint: {
          "line-color": ["match", ["get", "s"], ...ORDER.flatMap((s) => [s, COLOURS[s]]), "#888"] as unknown as string,
          "line-width": ["interpolate", ["linear"], ["zoom"], 15, ["match", ["get", "s"], "no_signs", 1.5, 3], 19, ["match", ["get", "s"], "no_signs", 3, 8]] as unknown as number,
          "line-dasharray": ["match", ["get", "s"], "no_signs", ["literal", [1.5, 1.5]], ["literal", [1, 0]]] as unknown as number[],
        },
      });
      map.addLayer({
        id: "paid", type: "circle", source: "paid", minzoom: PAID_MIN_ZOOM,
        paint: {
          "circle-color": ["match", ["get", "k"], "paid", PAID_COLOURS.paid, "banned", PAID_COLOURS.banned, PAID_COLOURS.free] as unknown as string,
          "circle-radius": ["interpolate", ["linear"], ["zoom"], 16, 3, 19, 7] as unknown as number,
          "circle-stroke-color": "#fff", "circle-stroke-width": 1.2,
        },
      });
      void refresh();
    });
    map.on("moveend", () => void refresh());
    map.on("click", (e) => {
      const hit = map.queryRenderedFeatures([[e.point.x - 6, e.point.y - 6], [e.point.x + 6, e.point.y + 6]], { layers: ["paid"] })[0];
      const place = hit ? paidById.current.get(String(hit.properties.id)) : undefined;
      if (place) { setSpot(null); setNearby(null); setPaidPick(place); return; }
      void ask(e.lngLat.lng, e.lngLat.lat);
    });
    map.on("mouseenter", "paid", () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", "paid", () => { map.getCanvas().style.cursor = ""; });
    map.on("mouseenter", "curbs", () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", "curbs", () => { map.getCanvas().style.cursor = ""; });
    return () => map.remove();
  }, [refresh, ask]);

  // Time or permits changed: recolour, and re-ask the open answer.
  useEffect(() => {
    void refresh();
    if (spot) void ask(spot.lngLat[0], spot.lngLat[1]);
    setPaidPick(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [at, users.join(","), showPaid]);

  // `quiet`: the automatic locate on open, which says nothing if it fails.
  const locate = useCallback((quiet = false) => {
    const fail = (msg: string) => { if (!quiet) setError(msg); };
    if (!navigator.geolocation) { fail(t.locateFailed); return; }
    navigator.geolocation.getCurrentPosition(
      (p) => {
        const c: [number, number] = [p.coords.longitude, p.coords.latitude];
        const [[w, s], [e, n]] = BOUNDS;
        if (c[0] < w || c[0] > e || c[1] < s || c[1] > n) { fail(t.locateOutside); return; }
        setError(null);
        mapRef.current?.flyTo({ center: c, zoom: 17 });
        void ask(c[0], c[1]);
      },
      (err) => {
        if (err.code !== err.PERMISSION_DENIED) fail(t.locateFailed);
        else fail(window.self !== window.top ? t.locateEmbedded : t.locateDenied);
      },
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 60_000 },
    );
  }, [ask, t]);

  // On open: go straight to the visitor's position if they already allowed it for this site;
  // otherwise ask them, with a card whose button brings up the browser's own permission prompt.
  // Not in an embed (the portfolio blocks location there), not after "Not now" or a refusal.
  const [askLocation, setAskLocation] = useState(false);
  useEffect(() => {
    if (!navigator.geolocation || window.self !== window.top) return;
    const ask = () => { if (localStorage.getItem("locationAsked") !== "no") setAskLocation(true); };
    if (!navigator.permissions?.query) { ask(); return; } // older Safari: no way to tell, so ask
    navigator.permissions.query({ name: "geolocation" }).then((st) => {
      if (st.state === "granted") locate(true);
      else if (st.state === "prompt") ask();
    }).catch(ask);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  const answerAsk = (yes: boolean) => {
    setAskLocation(false);
    if (yes) locate();
    else localStorage.setItem("locationAsked", "no");
  };

  const searchNearby = async () => {
    const map = mapRef.current;
    if (!map) return;
    const c = spot ? { lng: spot.lngLat[0], lat: spot.lngLat[1] } : map.getCenter();
    setBusy(true);
    try {
      const r = await api<{ results: Answer[] }>(`/api/nearby${query({ lon: c.lng.toFixed(6), lat: c.lat.toFixed(6), at, hours, user: users })}`);
      setSpot(null);
      setNearby(r.results);
      const src = map.getSource("picked") as maplibregl.GeoJSONSource | undefined;
      src?.setData({
        type: "FeatureCollection",
        features: r.results.filter((s) => s.geometry).map((s) => ({ type: "Feature", properties: {}, geometry: s.geometry! })),
      });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const focus = (a: Answer) => {
    const g = a.geometry;
    if (!g) return;
    const mid = g.coordinates[Math.floor(g.coordinates.length / 2)] as [number, number];
    mapRef.current?.flyTo({ center: mid, zoom: 18 });
  };

  const toggleUser = (u: UserClass) => setUsers((xs) => (xs.includes(u) ? xs.filter((x) => x !== u) : [...xs, u]));
  const presets: Preset[] = ["now", "plus1h", "tonight", "tomorrow8", "custom"];

  return (
    <div className="mapwrap">
      <div ref={box} className="map" role="application" aria-label={t.tapHint} />
      <section className="overlay glass card" aria-label={t.when}>
        <fieldset className="presets">
          <legend>{t.when}</legend>
          {presets.map((p) => (
            <label key={p} className={`pill ${preset === p ? "on" : ""}`}>
              <input type="radio" name="when" value={p} checked={preset === p} onChange={() => setPreset(p)} />
              {t[p]}
            </label>
          ))}
          {preset === "custom" && (
            <input type="datetime-local" aria-label={t.custom} value={custom} onChange={(e) => setCustom(e.target.value)} />
          )}
        </fieldset>
        <fieldset className="permits">
          <legend>{t.permits}</legend>
          {(["resident_permit", "disabled"] as UserClass[]).map((u) => (
            <label key={u}><input type="checkbox" checked={users.includes(u)} onChange={() => toggleUser(u)} /> {t[u]}</label>
          ))}
        </fieldset>
        <label className="inline">
          <input type="checkbox" checked={showPaid} onChange={() => setShowPaid(!showPaid)} /> {t.paidLayer}
        </label>
        {showPaid && (
          <ul className="legend" aria-label={t.paidLayer}>
            <li><i className="dot" style={{ background: PAID_COLOURS.paid }} aria-hidden="true" />{t.paidNow}</li>
            <li><i className="dot" style={{ background: PAID_COLOURS.free }} aria-hidden="true" />{t.paidFree}</li>
            <li><i className="dot" style={{ background: PAID_COLOURS.banned }} aria-hidden="true" />{t.paidBanned}</li>
            {zoom < PAID_MIN_ZOOM && <li>{t.paidZoom}</li>}
          </ul>
        )}
        <div className="row">
          <button className="btn" onClick={() => locate()}>{t.locate}</button>
          <label className="inline">
            {t.forAtLeast}
            <select value={hours} onChange={(e) => setHours(Number(e.target.value))}>
              {[1, 2, 3, 4, 8, 12, 24].map((h) => <option key={h} value={h}>{t.hours(h)}</option>)}
            </select>
          </label>
          <button className="btn ghost" onClick={() => void searchNearby()}>{t.whereCanI}</button>
        </div>
        <ul className="legend" aria-label={t.legend}>
          {ORDER.map((s) => <li key={s}><i style={{ background: COLOURS[s] }} aria-hidden="true" />{STATUS[lang][s]}</li>)}
        </ul>
        <p className="note" role="status" aria-live="polite">
          {error ? `${t.error}: ${error}` : !zoomOk ? t.zoomIn : busy ? t.loading : truncated ? t.truncated : t.tapHint}
        </p>
      </section>

      {askLocation && !spot && !nearby && !paidPick && (
        <aside className="panel glass askloc" aria-label={t.askLocationH}>
          <h2 className="h">{t.askLocationH}</h2>
          <p>{t.askLocationBody}</p>
          <div className="row">
            <button className="btn" onClick={() => answerAsk(true)}>{t.askLocationYes}</button>
            <button className="btn ghost" onClick={() => answerAsk(false)}>{t.askLocationNo}</button>
          </div>
          <p className="note">{t.askLocationPrivacy}</p>
        </aside>
      )}

      {(spot || nearby || paidPick) && (
        <aside className="panel glass" aria-label={t.whereCanI}>
          <button className="x" onClick={() => { setSpot(null); setNearby(null); setPaidPick(null); }} aria-label={t.close}>×</button>
          {paidPick && <PaidCard p={paidPick} />}
          {spot && spot.sides.length === 0 && <p>{t.noSide}</p>}
          {spot && spot.sides.map((a) => <AnswerCard key={a.stretch_id} a={a} at={at} users={users} />)}
          {nearby && (
            <>
              <h2 className="h">{t.whereCanI} <small>({t.forAtLeast} {t.hours(hours)})</small></h2>
              {nearby.length === 0 && <p>{t.noneFound}</p>}
              <ol className="nearby">
                {nearby.map((a) => (
                  <li key={a.stretch_id}>
                    <button className="linklike" onClick={() => focus(a)}>
                      <b>{a.street ?? "?"}</b> · {Math.round(a.distance_m ?? 0)} {t.m}
                    </button>
                    <AnswerCard a={a} at={at} users={users} />
                  </li>
                ))}
              </ol>
            </>
          )}
        </aside>
      )}
    </div>
  );
}
