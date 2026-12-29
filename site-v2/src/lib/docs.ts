import docsData from "@/content/docs-data.json";
import type { PageLocale } from "./locales";

export type DocHeading = {
  id: string;
  text: string;
  level: 2 | 3;
};

export type DocSection = {
  key: string;
  title: string;
};

export type DocPage = {
  key: string;
  slug: string;
  twinSlug: string;
  section: string;
  title: string;
  description: string;
  editUrl: string;
  headings: DocHeading[];
  html: string;
  searchText: string;
};

export type DocSearchItem = {
  slug: string;
  href: string;
  title: string;
  sectionTitle: string;
  description: string;
  headings: string[];
  snippet: string;
};

const typedData = docsData as {
  sections: Record<PageLocale, DocSection[]>;
  pages: Record<PageLocale, DocPage[]>;
};

export function getDocSections(locale: PageLocale): DocSection[] {
  return typedData.sections[locale];
}

export function getDocs(locale: PageLocale): DocPage[] {
  return typedData.pages[locale];
}

export function getDocHref(locale: PageLocale, slug: string): string {
  const isOverview = (locale === "en" && slug === "overview") || (locale === "fr" && slug === "apercu");
  if (isOverview) {
    return locale === "en" ? "/en/docs/" : "/fr/docs/";
  }
  return locale === "en" ? `/en/docs/${slug}/` : `/fr/docs/${slug}/`;
}

export function getDocBySlug(locale: PageLocale, slug?: string): DocPage | undefined {
  const pages = getDocs(locale);
  if (!slug) {
    return pages[0];
  }
  return pages.find((p) => p.slug === slug);
}

export function getDocNeighbors(locale: PageLocale, slug: string): { prev?: DocPage; next?: DocPage } {
  const pages = getDocs(locale);
  const idx = pages.findIndex((p) => p.slug === slug);
  if (idx === -1) return {};
  return {
    prev: idx > 0 ? pages[idx - 1] : undefined,
    next: idx < pages.length - 1 ? pages[idx + 1] : undefined,
  };
}

export function getDocTwinHref(locale: PageLocale, pathname: string): string | undefined {
  const other: PageLocale = locale === "fr" ? "en" : "fr";
  const prefix = locale === "fr" ? "/fr/docs/" : "/en/docs/";
  if (!pathname.startsWith(prefix)) return undefined;
  const rest = pathname.slice(prefix.length).replace(/\/+$/, "");
  if (!rest) {
    return other === "en" ? "/en/docs/" : "/fr/docs/";
  }
  const page = getDocBySlug(locale, rest);
  if (!page) return other === "en" ? "/en/docs/" : "/fr/docs/";
  return getDocHref(other, page.twinSlug);
}

export function getSearchIndex(locale: PageLocale): DocSearchItem[] {
  const sectionMap = new Map(getDocSections(locale).map((s) => [s.key, s.title]));
  return getDocs(locale).map((p) => ({
    slug: p.slug,
    href: getDocHref(locale, p.slug),
    title: p.title,
    sectionTitle: sectionMap.get(p.section) ?? p.section,
    description: p.description,
    headings: p.headings.map((h) => h.text),
    snippet: p.searchText.slice(0, 1400),
  }));
}
