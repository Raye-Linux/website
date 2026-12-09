export const locales = {
  fr: { name: "Français", home: "/", og: "fr_FR" },
  en: { name: "English", home: "/en/", og: "en_GB" },
  ru: { name: "Русский", home: "/ru/", og: "ru_RU" },
  uk: { name: "Українська", home: "/uk/", og: "uk_UA" },
} as const;

export type Locale = keyof typeof locales;

export const plannedLocales = { nb: "Norsk bokmål", sv: "Svenska" } as const;

export const routes = {
  docs: { fr: "/docs/", en: "/en/docs/", ru: "/ru/docs/", uk: "/uk/docs/" },
  desktop: { fr: "/bureau/", en: "/en/desktop/", ru: "/ru/desktop/", uk: "/uk/desktop/" },
  windows: { fr: "/programmes-windows/", en: "/en/windows-programs/", ru: "/ru/windows-programs/", uk: "/uk/windows-programs/" },
  games: { fr: "/jeux/", en: "/en/games/", ru: "/ru/games/", uk: "/uk/games/" },
  updates: { fr: "/mises-a-jour/", en: "/en/updates/", ru: "/ru/updates/", uk: "/uk/updates/" },
  security: { fr: "/securite/", en: "/en/security/", ru: "/ru/security/", uk: "/uk/security/" },
  hardware: { fr: "/materiel/", en: "/en/hardware/", ru: "/ru/hardware/", uk: "/uk/hardware/" },
  install: { fr: "/installer/", en: "/en/install/", ru: "/ru/install/", uk: "/uk/install/" },
  download: { fr: "/telecharger/", en: "/en/download/", ru: "/ru/download/", uk: "/uk/download/" },
  releases: { fr: "/versions/", en: "/en/releases/", ru: "/ru/releases/", uk: "/uk/releases/" },
  team: { fr: "/equipe/", en: "/en/team/", ru: "/ru/team/", uk: "/uk/team/" },
  community: { fr: "/communaute/", en: "/en/community/", ru: "/ru/community/", uk: "/uk/community/" },
  join: { fr: "/rejoindre/", en: "/en/join/", ru: "/ru/join/", uk: "/uk/join/" },
  source: { fr: "/code-source/", en: "/en/source/", ru: "/ru/source/", uk: "/uk/source/" },
  about: { fr: "/a-propos/", en: "/en/about/", ru: "/ru/about/", uk: "/uk/about/" },
  roadmap: { fr: "/feuille-de-route/", en: "/en/roadmap/", ru: "/ru/roadmap/", uk: "/uk/roadmap/" },
  questions: { fr: "/questions/", en: "/en/questions/", ru: "/ru/questions/", uk: "/uk/questions/" },
  privacy: { fr: "/confidentialite/", en: "/en/privacy/", ru: "/ru/privacy/", uk: "/uk/privacy/" },
  legal: { fr: "/mentions-legales/", en: "/en/legal/", ru: "/ru/legal/", uk: "/uk/legal/" },
  licenses: { fr: "/licences/", en: "/en/licenses/", ru: "/ru/licenses/", uk: "/uk/licenses/" },
} satisfies Record<string, Record<Locale, string>>;

export type PageKey = keyof typeof routes;
export const pageHref = (page: PageKey, locale: Locale) => routes[page][locale];

export const externalLinks = {
  community: "https://community.rayelinux.com",
  discord: "https://community.rayelinux.com",
  github: "https://github.com/Raye-Linux",
};
