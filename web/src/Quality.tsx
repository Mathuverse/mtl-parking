import { useEffect, useState } from "react";
import { useLang } from "./i18n";
import { api, type Meta } from "./lib";

interface QualityData {
  build: number;
  by_borough: { borough: string; signs: number; parsed: number }[];
  unparsed: { text: string; reason: string; signs: number }[];
  reasons: { reason: string; signs: number }[];
  poles: { total: number; snapped: number; near_corner: number };
  curb: { borough: string; km_with_signs: number; km: number }[];
  measured: {
    parser_precision: { right: number; parsed: number; sample: number; wilson_low: number; wilson_high: number; parser: string; doc: string };
    paid_crosscheck: { compared: number; same_schedule_pct: number; space_moments_pct: number; doc: string };
  };
}

const REPO = "https://github.com/Mathuverse/mtl-parking/blob/main/";

const T = {
  fr: {
    h: "Qualité des données",
    lede: "Ce que l'application sait et ne sait pas. Tous les chiffres sont mesurés sur les données ouvertes en service; la méthode est dans le dépôt.",
    coverage: "Panneaux lus", coverageSub: (p: number, n: number) => `${p.toLocaleString("fr-CA")} de ${n.toLocaleString("fr-CA")} panneaux en service`,
    precision: "Précision de l'analyseur", precisionSub: (r: number, n: number, lo: number) => `${r} sur ${n} panneaux tirés au hasard et étiquetés à la main avant l'analyse; intervalle à 95 % ${lo}–100 %`,
    snapped: "Poteaux rattachés à une rue", snappedSub: (s: number, n: number) => `${s.toLocaleString("fr-CA")} de ${n.toLocaleString("fr-CA")} (à 30 m ou moins)`,
    paid: "Accord avec l'Agence de mobilité durable", paidSub: (n: number, m: number) => `places tarifées ayant exactement le même horaire d'interdiction (${n.toLocaleString("fr-CA")} places); ${m} % des moments concordent`,
    byBorough: "Par arrondissement", borough: "Arrondissement", signs: "Panneaux", parsed: "Lus", curb: "Bordure avec panneaux",
    curbNote: "Une bordure sans panneau est affichée « aucun panneau », jamais « permis »: dans plusieurs arrondissements, l'inventaire de la Ville est presque vide.",
    unparsedH: "Panneaux que l'analyseur ne lit pas", reason: "Raison", text: "Texte du panneau",
    reasonsH: "Par raison", method: "Méthode", files: "Jeux de données",
    reasonNames: { "unknown words": "mots inconnus", grammar: "grammaire", conflict: "contradiction", "sub-plate not understood": "panonceau non compris" } as Record<string, string>,
  },
  en: {
    h: "Data quality",
    lede: "What the app knows and what it does not. Every number is measured on the open data in service; the method is in the repository.",
    coverage: "Signs read", coverageSub: (p: number, n: number) => `${p.toLocaleString("en-CA")} of ${n.toLocaleString("en-CA")} live signs`,
    precision: "Parser precision", precisionSub: (r: number, n: number, lo: number) => `${r} of ${n} randomly drawn signs, labelled by hand before parsing; 95% interval ${lo}–100%`,
    snapped: "Poles placed on a street", snappedSub: (s: number, n: number) => `${s.toLocaleString("en-CA")} of ${n.toLocaleString("en-CA")} (within 30 m)`,
    paid: "Agreement with the paid-parking agency", paidSub: (n: number, m: number) => `of paid spaces get exactly the same ban schedule (${n.toLocaleString("en-CA")} spaces); ${m}% of moments agree`,
    byBorough: "By borough", borough: "Borough", signs: "Signs", parsed: "Read", curb: "Curb with signs",
    curbNote: "A curb with no sign is shown as \"no signs\", never as \"allowed\": in several boroughs the city's inventory is nearly empty.",
    unparsedH: "Signs the parser does not read", reason: "Reason", text: "Sign text",
    reasonsH: "By reason", method: "Method", files: "Datasets",
    reasonNames: {} as Record<string, string>,
  },
};

const pct = (a: number, b: number) => (b ? Math.round((1000 * a) / b) / 10 : 0);
// The sign file writes "Ahuntsic - Cartierville", Géobase "Ahuntsic-Cartierville".
const key = (name: string) => name.normalize("NFC").replace(/\s*[-–]\s*/g, "-").toLowerCase();

export default function Quality() {
  const lang = useLang();
  const t = T[lang];
  const [q, setQ] = useState<QualityData | null>(null);
  const [meta, setMeta] = useState<(Meta & { files: Record<string, { portal_last_modified: string | null }> }) | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    api<QualityData>("/api/quality").then(setQ).catch((e: Error) => setErr(e.message));
    api<Meta & { files: Record<string, { portal_last_modified: string | null }> }>("/api/meta").then(setMeta).catch(() => undefined);
  }, []);
  if (err) return <div className="page"><p role="alert">{err}</p></div>;
  if (!q) return <div className="page"><p>…</p></div>;

  const total = q.by_borough.reduce((s, b) => s + b.signs, 0);
  const parsed = q.by_borough.reduce((s, b) => s + b.parsed, 0);
  const loc = lang === "fr" ? "fr-CA" : "en-CA";
  const num = (n: number) => n.toLocaleString(loc, { maximumFractionDigits: 1 });
  const curb = Object.fromEntries(q.curb.map((c) => [key(c.borough), c]));
  const rows = [
    ...q.by_borough.map((b) => ({ ...b, c: curb[key(b.borough)] })),
    // boroughs with curbs but no sign at all in the inventory
    ...q.curb.filter((c) => !q.by_borough.some((b) => key(b.borough) === key(c.borough)) && c.borough !== "?" && c.borough !== "N/A")
      .map((c) => ({ borough: c.borough, signs: 0, parsed: 0, c })),
  ];
  const pp = q.measured.parser_precision;
  const pc = q.measured.paid_crosscheck;
  const rn = (r: string) => t.reasonNames[r] ?? r;
  return (
    <div className="page">
      <header>
        <h1>{t.h}</h1>
        <p className="lede">{t.lede}</p>
      </header>
      <section className="kpis" aria-label={t.h}>
        <div className="kpi glass"><b>{num(pct(parsed, total))} %</b><span>{t.coverage}: {t.coverageSub(parsed, total)}</span></div>
        <div className="kpi glass"><b>{pp.right}/{pp.parsed}</b><span>{t.precision}: {t.precisionSub(pp.right, pp.parsed, pp.wilson_low)} (<a href={REPO + pp.doc}>{t.method}</a>)</span></div>
        <div className="kpi glass"><b>{num(pct(q.poles.snapped, q.poles.total))} %</b><span>{t.snapped}: {t.snappedSub(q.poles.snapped, q.poles.total)}</span></div>
        <div className="kpi glass"><b>{num(pc.same_schedule_pct)} %</b><span>{t.paid}: {t.paidSub(pc.compared, pc.space_moments_pct)} (<a href={REPO + pc.doc}>{t.method}</a>)</span></div>
      </section>

      <section className="card glass">
        <h2>{t.byBorough}</h2>
        <p className="note">{t.curbNote}</p>
        <div className="scroll">
          <table className="tbl">
            <thead><tr><th>{t.borough}</th><th className="n">{t.signs}</th><th className="n">{t.parsed}</th><th>{t.curb}</th></tr></thead>
            <tbody>
              {rows.map((b) => {
                const c = b.c;
                const share = c ? pct(c.km_with_signs, c.km) : null;
                return (
                  <tr key={b.borough}>
                    <td>{b.borough}</td>
                    <td className="n">{num(b.signs)}</td>
                    <td className="n">{b.signs ? `${num(pct(b.parsed, b.signs))} %` : "—"}</td>
                    <td>
                      {share === null ? "—" : (
                        <span style={{ display: "flex", gap: 8, alignItems: "center" }}>
                          <span className="bar" aria-hidden="true"><i style={{ width: `${share}%` }} /></span>
                          {num(share)} % <small className="note">({num(c!.km_with_signs)} / {num(c!.km)} km)</small>
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="card glass">
        <h2>{t.unparsedH}</h2>
        <ul className="legend" aria-label={t.reasonsH}>
          {q.reasons.map((r) => <li key={r.reason}>{rn(r.reason)}: <b>{num(r.signs)}</b></li>)}
        </ul>
        <div className="scroll">
          <table className="tbl">
            <thead><tr><th>{t.text}</th><th>{t.reason}</th><th className="n">{t.signs}</th></tr></thead>
            <tbody>
              {q.unparsed.map((u) => (
                <tr key={u.text + u.reason}><td><code lang="fr">{u.text}</code></td><td>{rn(u.reason)}</td><td className="n">{u.signs}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {meta && (
        <section className="card glass">
          <h2>{t.files}</h2>
          <table className="tbl">
            <tbody>
              {Object.entries(meta.files).map(([k, f]) => (
                <tr key={k}><td><code>{k}</code></td><td>{f.portal_last_modified?.slice(0, 10) ?? "—"}</td></tr>
              ))}
            </tbody>
          </table>
          <p className="note">{meta.attribution}</p>
        </section>
      )}
    </div>
  );
}
