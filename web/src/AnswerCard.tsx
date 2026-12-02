import { describeRule, duration, fmtWhen, headline, reason, SIDES, STATUS, useLang, useT } from "./i18n";
import { query, type Answer, type UserClass } from "./lib";

export function AnswerCard({ a, at, users }: { a: Answer; at: string | null; users: UserClass[] }) {
  const lang = useLang();
  const t = useT();
  const h = headline(a, lang);
  const side = a.side ? `${t.side} ${SIDES[lang][a.side] ?? a.side}` : null;
  const ics = `/api/reminder.ics${query({ stretch: a.stretch_id, at, lang, user: users })}`;
  return (
    <article className="answer" aria-labelledby={`a-${a.stretch_id}`}>
      <header>
        <p className="where">
          {[a.street, side, a.distance_m !== null ? `${Math.round(a.distance_m)} ${t.m}` : null].filter(Boolean).join(" · ")}
        </p>
        <h3 id={`a-${a.stretch_id}`} className={`verdict ${h.tone}`}>{h.word}</h3>
        <p className="detail">{h.detail}</p>
      </header>
      {a.allowed_minutes !== null && (
        <p className="stay">
          {t.stayFor}: <b>{a.allowed_minutes === -1 ? (lang === "fr" ? "14 j et plus" : "14 days or more") : duration(a.allowed_minutes, lang)}</b>
        </p>
      )}
      {a.until && a.next_status && (
        <p className="next">
          {t.then} ({fmtWhen(a.until, lang)}): {STATUS[lang][a.next_status]}
          {a.next_max_minutes ? ` · ${duration(a.next_max_minutes, lang)} max.` : ""}
        </p>
      )}
      {!a.until && a.status !== "no_signs" && a.status !== "unknown" && <p className="next">{t.noChange}</p>}
      {a.notes.includes("school days are approximated") && <p className="note">{t.schoolNote}</p>}
      {a.allowed_minutes !== null && a.allowed_minutes !== -1 && a.status !== "no_signs" && (
        <a className="btn ghost" href={ics} download>{t.remind}</a>
      )}
      {a.signs.length > 0 && (
        <details open={a.signs.length <= 3}>
          <summary>{t.signs} ({a.signs.length})</summary>
          <ul className="signs">
            {a.signs.map((s) => (
              <li key={s.sign_id} className={s.in_force ? "on" : ""}>
                <code className="signtext" lang="fr">{s.text}</code>
                {s.plates.map((p, i) => <code key={i} className="plate" lang="fr">{t.plates}: {p}</code>)}
                <span className="parsed">
                  {s.rule ? `${t.parsedAs}: ${describeRule(s.rule, lang)}` : `${t.notParsed}${s.unparsed_reason ? ` (${reason(s.unparsed_reason, lang)})` : ""}`}
                </span>
                <span className="meta">
                  {s.code ? `RPA ${s.code} · ` : ""}#{s.sign_id}
                  {s.in_force && <b className="tag">{t.inForce}</b>}
                </span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </article>
  );
}
