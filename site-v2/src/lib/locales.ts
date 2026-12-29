export const locales = {
  en: { name: "English", home: "/en/", og: "en_GB", intl: "en-CA", dates: "en-GB" },
  fr: { name: "Français", home: "/fr/", og: "fr_FR", intl: "fr-CA", dates: "fr-CA" },
  ru: { name: "Русский", home: "/ru/", og: "ru_RU", intl: "ru-RU", dates: "ru-RU" },
  uk: { name: "Українська", home: "/uk/", og: "uk_UA", intl: "uk-UA", dates: "uk-UA" },
} as const;

export type Locale = keyof typeof locales;
/** Languages that have every page. The others have a home page and link the English pages. */
export type PageLocale = "fr" | "en";
export const hasPages = (locale: Locale): locale is PageLocale => locale === "fr" || locale === "en";
export const pageLocale = (locale: Locale): PageLocale => (hasPages(locale) ? locale : "en");

/** hreflang alternates of the four home pages. */
export const homeLanguages = {
  ...Object.fromEntries(Object.entries(locales).map(([key, value]) => [key, value.home])),
  "x-default": "/",
};

export const plannedLocales = { nb: "Norsk bokmål", sv: "Svenska" } as const;

export const routes = {
  docs: { fr: "/fr/docs/", en: "/en/docs/" },
  desktop: { fr: "/fr/bureau/", en: "/en/desktop/" },
  windows: { fr: "/fr/programmes-windows/", en: "/en/windows-programs/" },
  games: { fr: "/fr/jeux/", en: "/en/games/" },
  updates: { fr: "/fr/mises-a-jour/", en: "/en/updates/" },
  security: { fr: "/fr/securite/", en: "/en/security/" },
  hardware: { fr: "/fr/materiel/", en: "/en/hardware/" },
  install: { fr: "/fr/installer/", en: "/en/install/" },
  download: { fr: "/fr/telecharger/", en: "/en/download/" },
  releases: { fr: "/fr/versions/", en: "/en/releases/" },
  team: { fr: "/fr/equipe/", en: "/en/team/" },
  community: { fr: "/fr/communaute/", en: "/en/community/" },
  partners: { fr: "/fr/partenaires/", en: "/en/partners/" },
  donate: { fr: "/fr/don/", en: "/en/donate/" },
  thankYou: { fr: "/fr/merci/", en: "/en/thank-you/" },
  join: { fr: "/fr/rejoindre/", en: "/en/join/" },
  source: { fr: "/fr/code-source/", en: "/en/source/" },
  about: { fr: "/fr/a-propos/", en: "/en/about/" },
  whatsNew: { fr: "/fr/nouveautes/", en: "/en/whats-new/" },
  reviews: { fr: "/fr/#avis", en: "/en/#reviews" },
  questions: { fr: "/fr/questions/", en: "/en/questions/" },
  privacy: { fr: "/fr/confidentialite/", en: "/en/privacy/" },
  legal: { fr: "/fr/mentions-legales/", en: "/en/legal/" },
  licenses: { fr: "/fr/licences/", en: "/en/licenses/" },
} satisfies Record<string, Record<PageLocale, string>>;

export type PageKey = keyof typeof routes;
/** The reviews are a section of each home page, so every language has its own. */
const onHomePage = (page: PageKey) => page === "reviews";
export const pageHref = (page: PageKey, locale: Locale) =>
  onHomePage(page) && !hasPages(locale) ? `${locales[locale].home}#reviews` : routes[page][pageLocale(locale)];
/** True when the link leaves the reader's language for an English page. */
export const leadsToEnglish = (page: PageKey, locale: Locale) => !hasPages(locale) && !onHomePage(page);

/** Id of the reviews section on each home page; the old pages redirect to it. */
export const reviewsAnchor = { fr: "avis", en: "reviews", ru: "reviews", uk: "reviews" } satisfies Record<Locale, string>;
/** Where sign-in comes back to: the backend refuses a "#" in the path, and these old pages redirect to the section. */
export const reviewsReturn = { fr: "/fr/avis/", en: "/en/reviews/", ru: "/ru/reviews/", uk: "/uk/reviews/" } satisfies Record<Locale, string>;

export const externalLinks = {
  community: "https://community.rayelinux.com",
  discord: "https://discord.gg/rayelinux",
  github: "https://github.com/Raye-Linux",
  youtube: "https://www.youtube.com/@rayelinux",
  tiktok: "https://www.tiktok.com/@rayelinux",
};
