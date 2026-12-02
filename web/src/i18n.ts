// French first (the city's language and the signs'), English on request. Sign texts are never
// translated: they stay exactly as posted. The parsed rule is shown in the chosen language.
import { createContext, useContext } from "react";
import { PARKABLE, TZ, type Answer, type RuleLabel, type Status } from "./lib";

export type Lang = "fr" | "en";

const S = {
  fr: {
    title: "Stationner ici? MTL",
    map: "Carte",
    quality: "Qualité des données",
    about: "À propos",
    langSwitch: "English",
    when: "Quand",
    now: "Maintenant",
    plus1h: "+1 h",
    tonight: "Ce soir 20 h",
    tomorrow8: "Demain 8 h",
    custom: "Autre moment",
    permits: "J'ai",
    resident_permit: "une vignette de résident (SRRR)",
    disabled: "une vignette pour personne handicapée",
    zoomIn: "Zoomez pour voir les bordures de rue.",
    loading: "Chargement…",
    tapHint: "Touchez une rue pour savoir si vous pouvez vous y stationner.",
    locate: "Ma position",
    locateFailed: "Position non disponible pour le moment. Réessayez dehors ou avec le Wi-Fi activé.",
    locateDenied: "Localisation bloquée. Autorisez-la pour ce site (icône à gauche de l'adresse), puis réessayez.",
    locateEmbedded: "La localisation est bloquée dans cet aperçu: ouvrez la carte en plein écran.",
    askLocationH: "Utiliser votre position?",
    askLocationBody: "La carte peut se placer là où vous êtes et répondre pour la rue la plus proche.",
    askLocationYes: "Utiliser ma position",
    askLocationNo: "Pas maintenant",
    askLocationPrivacy: "Votre navigateur vous demandera d'abord la permission. La position sert seulement à répondre: l'application ne la conserve pas, et aucune adresse IP n'est journalisée avec elle.",
    locateOutside: "Vous semblez être hors de la région de Montréal: la carte ne couvre que l'île et ses environs.",
    whereCanI: "Où me stationner?",
    forAtLeast: "pour au moins",
    hours: (h: number) => `${h} h`,
    search: "Chercher ici",
    noneFound: "Aucune bordure trouvée dans ce rayon pour cette durée.",
    close: "Fermer",
    side: "Côté",
    signs: "Panneaux",
    plates: "Panonceau",
    inForce: "en vigueur",
    notParsed: "Non lu par l'analyseur",
    parsedAs: "Lu comme",
    until: "jusqu'à",
    then: "Ensuite",
    noChange: "Aucun changement dans les 14 prochains jours.",
    stayFor: "Vous pouvez rester",
    remind: "Rappel pour déplacer la voiture (.ics)",
    noSide: "Aucune bordure à moins de 40 m de ce point.",
    truncated: "Trop de bordures: certaines ne sont pas affichées. Zoomez.",
    demoBar: (date: string | null) => `Données ouvertes de la Ville de Montréal · panneaux datés du ${date ?? "?"} · `,
    sourceLink: "code source sur GitHub",
    disclaimer: "La signalisation sur place a toujours préséance. Démo, pas un avis juridique.",
    noRealtime: "Aucune donnée de disponibilité en temps réel.",
    error: "Erreur",
    legend: "Légende",
    m: "m",
    yes: "Oui",
    no: "Non",
    maybe: "Peut-être",
    unknownHead: "Je ne sais pas",
    noSignsHead: "Aucun panneau répertorié",
    noSignsBody: "L'inventaire de la Ville n'a aucun panneau ici. Ça ne veut pas dire que c'est permis: vérifiez sur place.",
    unknownBody: "Un panneau couvre cette bordure mais n'a pas pu être lu.",
    schoolNote: "Les jours d'école sont approximatifs.",
    fullscreen: "Plein écran",
    openFull: "Ouvrir en plein écran",
    paidLayer: "Places tarifées (Agence de mobilité durable)",
    paidNow: "payante à ce moment", paidFree: "gratuite à ce moment", paidBanned: "interdite à ce moment",
    paidZoom: "zoomez pour voir les places",
  },
  en: {
    title: "Can I Park Here? MTL",
    map: "Map",
    quality: "Data quality",
    about: "About",
    langSwitch: "Français",
    when: "When",
    now: "Now",
    plus1h: "+1 h",
    tonight: "Tonight 8 pm",
    tomorrow8: "Tomorrow 8 am",
    custom: "Other time",
    permits: "I have",
    resident_permit: "a resident permit (SRRR)",
    disabled: "a disabled parking permit",
    zoomIn: "Zoom in to see the curbs.",
    loading: "Loading…",
    tapHint: "Tap a street to see whether you can park there.",
    locate: "My location",
    locateFailed: "Location not available right now. Try outdoors or with Wi-Fi on.",
    locateDenied: "Location is blocked. Allow it for this site (icon left of the address), then try again.",
    locateEmbedded: "Location is blocked in this preview: open the map full screen.",
    askLocationH: "Use your location?",
    askLocationBody: "The map can move to where you are and answer for the nearest street.",
    askLocationYes: "Use my location",
    askLocationNo: "Not now",
    askLocationPrivacy: "Your browser will ask for permission first. Your position is only used to answer: the app does not store it, and no IP address is logged with it.",
    locateOutside: "You seem to be outside the Montréal area: the map only covers the island and nearby.",
    whereCanI: "Where can I park?",
    forAtLeast: "for at least",
    hours: (h: number) => `${h} h`,
    search: "Search here",
    noneFound: "No curb found within this radius for that long.",
    close: "Close",
    side: "Side",
    signs: "Signs",
    plates: "Sub-plate",
    inForce: "in force",
    notParsed: "Not read by the parser",
    parsedAs: "Read as",
    until: "until",
    then: "Then",
    noChange: "No change within the next 14 days.",
    stayFor: "You can stay",
    remind: "Move-by reminder (.ics)",
    noSide: "No curb within 40 m of this point.",
    truncated: "Too many curbs: some are not shown. Zoom in.",
    demoBar: (date: string | null) => `Open data from the City of Montréal · signs dated ${date ?? "?"} · `,
    sourceLink: "source on GitHub",
    disclaimer: "Posted signs on the street always take precedence. This is a demo, not legal advice.",
    noRealtime: "No real-time availability data.",
    error: "Error",
    legend: "Legend",
    m: "m",
    yes: "Yes",
    no: "No",
    maybe: "Maybe",
    unknownHead: "Don't know",
    noSignsHead: "No signs on record",
    noSignsBody: "The city's inventory has no sign here. That does not mean parking is allowed: check on site.",
    unknownBody: "A sign covers this curb but could not be read.",
    schoolNote: "School days are approximated.",
    fullscreen: "Full screen",
    openFull: "Open full screen",
    paidLayer: "Paid spaces (Agence de mobilité durable)",
    paidNow: "paid at that time", paidFree: "free at that time", paidBanned: "banned at that time",
    paidZoom: "zoom in to see the spaces",
  },
} as const;

export type Strings = (typeof S)["fr"];
export const strings = (lang: Lang): Strings => S[lang] as Strings;

export const LangContext = createContext<Lang>("fr");
export const useLang = () => useContext(LangContext);
export const useT = () => strings(useLang());

/** Why the parser refused a sign, in the visitor's language (the API gives English keys). */
export const REASONS: Record<Lang, Record<string, string>> = {
  fr: { "unknown words": "mots inconnus", grammar: "grammaire", conflict: "contradiction", "sub-plate not understood": "panonceau non compris" },
  en: {},
};
export const reason = (r: string, lang: Lang) => REASONS[lang][r] ?? r;

export const STATUS: Record<Lang, Record<Status, string>> = {
  fr: {
    no_stopping: "Arrêt interdit", no_parking: "Stationnement interdit", reserved: "Réservé",
    unknown: "Inconnu", paid: "Payant", limited: "Durée limitée", allowed: "Permis", no_signs: "Aucun panneau",
  },
  en: {
    no_stopping: "No stopping", no_parking: "No parking", reserved: "Reserved",
    unknown: "Unknown", paid: "Paid", limited: "Time limit", allowed: "Allowed", no_signs: "No signs",
  },
};

const DAYS: Record<Lang, Record<string, string>> = {
  fr: { mon: "lun", tue: "mar", wed: "mer", thu: "jeu", fri: "ven", sat: "sam", sun: "dim" },
  en: { mon: "Mon", tue: "Tue", wed: "Wed", thu: "Thu", fri: "Fri", sat: "Sat", sun: "Sun" },
};

const CLASSES: Record<Lang, Record<string, string>> = {
  fr: {
    resident_permit: "vignette de résident (SRRR)", permit_holder: "détenteurs de permis", disabled: "personnes handicapées",
    disabled_drop_off: "débarcadère pour personnes handicapées", delivery: "livraison", taxi: "taxis",
    ev_charging: "véhicules en recharge", school_bus: "autobus scolaires", bus: "autobus", tour_bus: "autocars",
    daycare: "garderie", drop_off: "débarcadère", car_sharing: "autopartage", authorized_vehicles: "véhicules autorisés",
    city_vehicles: "véhicules de la Ville", police: "police", motorcycle: "motos", diplomatic: "corps diplomatique", hotel: "hôtel",
  },
  en: {
    resident_permit: "resident permit (SRRR)", permit_holder: "permit holders", disabled: "disabled permit holders",
    disabled_drop_off: "disabled drop-off", delivery: "deliveries", taxi: "taxis", ev_charging: "charging electric vehicles",
    school_bus: "school buses", bus: "buses", tour_bus: "coaches", daycare: "daycare", drop_off: "drop-off",
    car_sharing: "car sharing", authorized_vehicles: "authorized vehicles", city_vehicles: "city vehicles",
    police: "police", motorcycle: "motorcycles", diplomatic: "diplomatic corps", hotel: "hotel",
  },
};

const MONTHS_FR = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];
const MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function monthDay(md: string, lang: Lang): string {
  const [m, d] = md.split("-").map(Number);
  return lang === "fr" ? `${d} ${MONTHS_FR[m - 1]}` : `${MONTHS_EN[m - 1]} ${d}`;
}

function hhmm(t: string, lang: Lang): string {
  const [h, m] = t.split(":");
  if (lang === "fr") return m === "00" ? `${Number(h)} h` : `${Number(h)} h ${m}`;
  return `${h}:${m}`;
}

function duration(min: number, lang: Lang): string {
  if (min < 60) return `${min} min`;
  const h = Math.floor(min / 60), m = min % 60;
  if (lang === "fr") return m ? `${h} h ${m}` : `${h} h`;
  return m ? `${h} h ${m} min` : `${h} h`;
}
export { duration };

/** One line saying what a parsed rule means. */
export function describeRule(r: RuleLabel, lang: Lang): string {
  const fr = lang === "fr";
  const head = {
    no_stopping: fr ? "Arrêt interdit" : "No stopping",
    no_parking: fr ? "Stationnement interdit" : "No parking",
    parking: fr ? "Stationnement permis" : "Parking allowed",
    modifier: fr ? "Précision sous un panneau" : "Sub-plate",
  }[r.action];
  const parts: string[] = [head];
  if (r.paid) parts.push(fr ? "payant" : "paid");
  if (r.max_minutes) parts.push(fr ? `${duration(r.max_minutes, lang)} max.` : `${duration(r.max_minutes, lang)} max`);
  if (r.vehicle === "truck") parts.push(fr ? "camions" : "trucks");
  const scheds = (r.schedules ?? []).map((s) => {
    const days = s.days ? s.days.map((d) => DAYS[lang][d]).join(", ") : "";
    const wins = (s.windows ?? []).map(([a, b]) => `${hhmm(a, lang)}–${hhmm(b, lang)}`).join(", ");
    return [wins, days].filter(Boolean).join(" ");
  });
  parts.push(scheds.length ? scheds.join("; ") : (fr ? "en tout temps" : "at all times"));
  if (r.season) parts.push(fr ? `du ${monthDay(r.season[0], lang)} au ${monthDay(r.season[1], lang)}` : `${monthDay(r.season[0], lang)} to ${monthDay(r.season[1], lang)}`);
  if (r.school_days) parts.push(fr ? "jours d'école" : "school days");
  if (r.exempt?.length) parts.push((fr ? "sauf " : "except ") + r.exempt.map((c) => CLASSES[lang][c] ?? c).join(", "));
  if (r.reserved_for?.length) parts.push((fr ? "réservé: " : "reserved for ") + r.reserved_for.map((c) => CLASSES[lang][c] ?? c).join(", "));
  if (r.permit_zone) parts.push(fr ? `secteur ${r.permit_zone}` : `zone ${r.permit_zone}`);
  if (r.side) parts.push({ both: fr ? "des deux côtés" : "both sides", left: fr ? "côté gauche" : "left side", right: fr ? "côté droit" : "right side" }[r.side] ?? r.side);
  return parts.join(" · ");
}

export function fmtWhen(iso: string, lang: Lang): string {
  const d = new Date(iso);
  return new Intl.DateTimeFormat(lang === "fr" ? "fr-CA" : "en-CA", {
    timeZone: TZ, weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).format(d);
}

export const SIDES: Record<Lang, Record<string, string>> = {
  fr: { n: "nord", ne: "nord-est", e: "est", se: "sud-est", s: "sud", sw: "sud-ouest", w: "ouest", nw: "nord-ouest" },
  en: { n: "north", ne: "northeast", e: "east", se: "southeast", s: "south", sw: "southwest", w: "west", nw: "northwest" },
};

/** The one-line answer: "Yes until Tue 08:00", "No: street cleaning", ... */
export function headline(a: Answer, lang: Lang): { word: string; tone: "yes" | "no" | "maybe" | "unknown"; detail: string } {
  const t = strings(lang);
  if (a.status === "no_signs") return { word: t.noSignsHead, tone: "unknown", detail: t.noSignsBody };
  if (a.status === "unknown") return { word: t.unknownHead, tone: "unknown", detail: t.unknownBody };
  const until = a.until ? `${t.until} ${fmtWhen(a.until, lang)}` : "";
  if (PARKABLE.includes(a.status)) {
    const bits = [STATUS[lang][a.status]];
    if (a.max_minutes) bits.push(`${duration(a.max_minutes, lang)} max.`);
    if (until) bits.push(until);
    return { word: t.yes, tone: a.status === "allowed" ? "yes" : "maybe", detail: bits.join(" · ") };
  }
  const cause = a.signs.filter((s) => s.in_force && s.effect === a.status).map((s) => s.text)[0];
  const bits = [STATUS[lang][a.status]];
  if (until) bits.push(until);
  if (cause) bits.push(cause);
  return { word: t.no, tone: "no", detail: bits.join(" · ") };
}
