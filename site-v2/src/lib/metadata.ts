import type { Metadata } from "next";
import { shotText } from "./hero-shot";
import { messages } from "@/content/messages";
import { homeLanguages, locales, pageLocale, type Locale } from "./locales";

export const siteOrigin = "https://www.rayelinux.com";
export function homeMetadata(locale: Locale, options?: { canonical?: string; ogUrl?: string }): Metadata {
  const t = messages[locale];
  const canonical = options?.canonical ?? locales[locale].home;
  const ogUrl = options?.ogUrl ?? canonical;
  const image = { url: `/assets/shots/desktop-${pageLocale(locale)}-1600.jpg`, width: 1600, height: 1000, alt: shotText(t.hero.shotAlt, locale) };
  return {
    metadataBase: new URL(siteOrigin), title: t.title, description: t.description,
    applicationName: "Raye Linux", icons: { icon: "/assets/favicon.svg" },
    alternates: { canonical, languages: homeLanguages },
    openGraph: { type: "website", siteName: "Raye Linux", title: t.title, description: t.description, url: ogUrl, locale: locales[locale].og, alternateLocale: Object.entries(locales).filter(([key]) => key !== locale).map(([, value]) => value.og), images: [image] },
    twitter: { card: "summary_large_image", title: t.title, description: t.description, images: [image] },
  };
}
