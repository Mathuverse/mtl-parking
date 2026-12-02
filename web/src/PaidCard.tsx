import type React from "react";
import { useLang, type Lang } from "./i18n";
import type { PaidPeriod, PaidPlace } from "./lib";

const T = {
  fr: {
    head: "Place tarifée", lot: "stationnement hors rue", disabled: "réservée aux personnes handicapées",
    paidNow: "Payant à ce moment", freeNow: "Gratuit à ce moment (hors des heures payantes)",
    bannedNow: "Interdit à ce moment", rate: "Tarif", perHour: "/ h", max: "Durée max.", dayMax: "max. par jour",
    hours: "Heures payantes", bans: "Interdictions", season: (a: string, b: string) => `du ${a} au ${b}`,
    source: "Source: Agence de mobilité durable. Disponibilité en temps réel non publiée.",
    other: "Autres règles, non évaluées par l'app", days: ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"],
    allYear: "toute l'année",
  },
  en: {
    head: "Paid space", lot: "off-street lot", disabled: "for disabled permit holders",
    paidNow: "Paid at that time", freeNow: "Free at that time (outside paid hours)",
    bannedNow: "Not allowed at that time", rate: "Rate", perHour: "/ h", max: "Max stay", dayMax: "daily max",
    hours: "Paid hours", bans: "Bans", season: (a: string, b: string) => `${a} to ${b}`,
    source: "Source: Agence de mobilité durable. Real-time availability is not published.",
    other: "Other rules, not evaluated by the app", days: ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    allYear: "all year",
  },
};

const money = (cents: number, lang: Lang) =>
  (cents / 100).toLocaleString(lang === "fr" ? "fr-CA" : "en-CA", { style: "currency", currency: "CAD" });

/** "lun–ven", "sam, dim", "lun, mer, ven". */
export function dayRange(days: number[], lang: Lang): string {
  const names = T[lang].days;
  const d = [...days].sort((a, b) => a - b);
  if (d.length === 7) return lang === "fr" ? "tous les jours" : "every day";
  const contiguous = d.length > 2 && d.every((x, i) => i === 0 || x === d[i - 1] + 1);
  return contiguous ? `${names[d[0]]}–${names[d[d.length - 1]]}` : d.map((x) => names[x]).join(", ");
}

function hm(t: string, lang: Lang) {
  const [h, m] = t.split(":");
  return lang === "fr" ? (m === "00" ? `${Number(h)} h` : `${Number(h)} h ${m}`) : `${h}:${m}`;
}

export const periodText = (p: PaidPeriod, lang: Lang) =>
  p.start === "00:00" && p.end === "24:00"
    ? `${dayRange(p.days, lang)}, 24 h`
    : `${dayRange(p.days, lang)} ${hm(p.start, lang)}–${hm(p.end, lang)}`;

function ddmm(s: string, lang: Lang) {
  const d = new Date(2026, Number(s.slice(2)) - 1, Number(s.slice(0, 2)));
  return d.toLocaleDateString(lang === "fr" ? "fr-CA" : "en-CA", { day: "numeric", month: "short" });
}

export function PaidCard({ p }: { p: PaidPlace }) {
  const lang = useLang();
  const t = T[lang];
  const state = p.banned_now ? ["no", t.bannedNow] : p.paid_now ? ["maybe", t.paidNow] : ["yes", t.freeNow];
  return (
    <article className="answer" aria-labelledby={`p-${p.id}`}>
      <header>
        <p className="where">{[p.street, p.lot ? t.lot : null, p.disabled ? t.disabled : null, `#${p.id}`].filter(Boolean).join(" · ")}</p>
        <h3 id={`p-${p.id}`} className={`verdict ${state[0]}`}>{t.head}</h3>
        <p className="detail">{state[1]}</p>
      </header>
      <dl className="facts">
        {p.rate_cents !== null && <><dt>{t.rate}</dt><dd>{money(p.rate_cents, lang)} {t.perHour}{p.max_cents ? ` · ${money(p.max_cents, lang)} ${t.dayMax}` : ""}</dd></>}
        {p.max_hours !== null && p.max_hours > 0 && p.max_hours < 24 && <><dt>{t.max}</dt><dd>{p.max_hours} h</dd></>}
        {p.paid_hours.length > 0 && <><dt>{t.hours}</dt><dd>{p.paid_hours.map((x) => periodText(x, lang)).join(" · ")}</dd></>}
      </dl>
      {p.bans.length > 0 && (
        <>
          <p className="next">{t.bans}</p>
          <ul className="signs">
            {p.bans.map((b) => (
              <li key={b.code} className={b.code === p.banned_now ? "on" : ""}>
                <span className="parsed">
                  {b.periods.map((x) => periodText(x, lang)).join(" · ")}
                  {" ("}{b.season[0] === "0101" && b.season[1] === "3112" ? t.allYear : t.season(ddmm(b.season[0], lang), ddmm(b.season[1], lang))}{")"}
                </span>
                <code className="signtext" lang="fr">{b.text}</code>
              </li>
            ))}
          </ul>
        </>
      )}
      {p.other.length > 0 && (
        <p className="note">{t.other}: {p.other.map((x, i) => <code key={i} lang="fr">{x}</code>).reduce<React.ReactNode[]>((acc, el, i) => (i ? [...acc, " · ", el] : [el]), [])}</p>
      )}
      <p className="note">{t.source}</p>
    </article>
  );
}
