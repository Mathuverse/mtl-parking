import { StrictMode, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";
import { LangContext, strings, type Lang } from "./i18n";
import { api, type Meta } from "./lib";
import MapPage from "./MapPage";
import Quality from "./Quality";

function useHash() {
  const [hash, setHash] = useState(location.hash || "#/");
  useEffect(() => {
    const on = () => setHash(location.hash || "#/");
    addEventListener("hashchange", on);
    return () => removeEventListener("hashchange", on);
  }, []);
  return hash;
}

function initialLang(): Lang {
  const saved = localStorage.getItem("lang");
  if (saved === "fr" || saved === "en") return saved;
  return new URLSearchParams(location.search).get("lang") === "en" ? "en" : "fr";
}

function App() {
  const hash = useHash();
  const [lang, setLang] = useState<Lang>(initialLang);
  const [meta, setMeta] = useState<Meta | null>(null);
  const t = strings(lang);
  const pages = [
    { hash: "#/", label: t.map },
    { hash: "#/quality", label: t.quality },
  ];
  const page = pages.find((p) => p.hash === hash) ?? pages[0];
  const embedded = window.self !== window.top;

  useEffect(() => { api<Meta>("/api/meta").then(setMeta).catch(() => setMeta(null)); }, []);
  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = `${page.label} · ${t.title}`;
    localStorage.setItem("lang", lang);
  }, [lang, page, t]);

  const dated = meta?.signs_dated ? meta.signs_dated.slice(0, 10) : null;
  return (
    <LangContext.Provider value={lang}>
      <div className="app">
        <header className="top">
          <a className="brand" href="#/"><i aria-hidden="true" />{t.title}</a>
          <nav className="tabs glass" aria-label="Pages">
            {pages.map((p) => <a key={p.hash} href={p.hash} aria-current={p === page ? "page" : undefined}>{p.label}</a>)}
          </nav>
          <span className="spacer" />
          {embedded && <a className="btn ghost small" href={location.href} target="_blank" rel="noopener">{t.openFull}</a>}
          <button className="btn ghost small" lang={lang === "fr" ? "en" : "fr"} onClick={() => setLang(lang === "fr" ? "en" : "fr")}>
            {t.langSwitch}
          </button>
        </header>
        <main>
          {page.hash === "#/" && <MapPage />}
          {page.hash === "#/quality" && <Quality />}
        </main>
        <footer className="demobar">
          <span>{t.demoBar(dated)}<a href={meta?.source ?? "https://github.com/Mathuverse/mtl-parking"}>{t.sourceLink}</a></span>
          <strong>{t.disclaimer}</strong>
          <span>{t.noRealtime}</span>
        </footer>
      </div>
    </LangContext.Provider>
  );
}

createRoot(document.getElementById("root")!).render(<StrictMode><App /></StrictMode>);

if ("serviceWorker" in navigator && import.meta.env.PROD) {
  addEventListener("load", () => { void navigator.serviceWorker.register("/sw.js"); });
}
