import "server-only";
import { readFileSync } from "node:fs";
import path from "node:path";
import { cache } from "react";
import { notFound } from "next/navigation";
import type { Metadata } from "next";
import legacyRoutes from "@/content/legacy-routes.json";
import type { Locale } from "./locales";
import { siteOrigin } from "./metadata";

const FRENCH_UNPREFIXED = new Set([
  "/",
  "/docs/",
  "/don/",
  "/equipe/",
  "/merci/",
  "/partenaires/",
  ...legacyRoutes
    .filter((entry) => entry.source.startsWith("/fr/"))
    .map((entry) => entry.source.slice(3)),
]);

function prefixFrenchHref(href: string) {
  const [rawPath, hash = ""] = href.split("#");
  const suffix = hash ? `#${hash}` : "";
  if (rawPath === "/") return `/fr/${suffix}`;
  const normalized = rawPath.endsWith("/") ? rawPath : `${rawPath}/`;
  if (FRENCH_UNPREFIXED.has(normalized)) return `/fr${normalized}${suffix}`;
  return href;
}

function rewriteFrenchLinks(html: string) {
  return html.replace(/href="(\/[^"]*)"/g, (full, href: string) => {
    if (
      href.startsWith("/fr/") ||
      href.startsWith("/en/") ||
      href.startsWith("/ru/") ||
      href.startsWith("/uk/") ||
      href.startsWith("/assets/") ||
      href.startsWith("/api/")
    ) {
      return full;
    }
    return `href="${prefixFrenchHref(href)}"`;
  });
}

function normalizeAlternate(hreflang: string, url: string) {
  if (hreflang !== "fr") return url;
  if (!url.startsWith(siteOrigin)) return url;
  const rel = url.slice(siteOrigin.length) || "/";
  if (rel.startsWith("/fr/")) return url;
  return `${siteOrigin}${prefixFrenchHref(rel)}`;
}

export const getLegacyPage = cache((pathname: string) => {
  const route = legacyRoutes.find((entry) => entry.source === pathname);
  if (!route) notFound();
  const html = readFileSync(path.join(process.cwd(), "public", route.destination), "utf8");
  const main = html.match(/<main\b[^>]*>([\s\S]*?)<\/main>/);
  if (!main) throw new Error(`Missing content in ${pathname}`);
  const isFrench = pathname.startsWith("/fr/");
  return {
    content: isFrench ? rewriteFrenchLinks(main[1]) : main[1],
    classes: html.match(/<body class="([^"]*)"/)?.[1] ?? "v1",
    mainClass: html.match(/<main\b[^>]*class="([^"]*)"/)?.[1],
    title: decode(html.match(/<title>(.*?)<\/title>/)?.[1] ?? "Raye Linux"),
    description: decode(html.match(/<meta name="description" content="([^"]*)"/)?.[1] ?? ""),
    alternates: Object.fromEntries(
      [...html.matchAll(/<link rel="alternate" hreflang="([^"]*)" href="([^"]*)"/g)].map((match) => [
        match[1],
        normalizeAlternate(match[1], match[2]),
      ])
    ),
    scripts: [...html.matchAll(/<script src="([^"]*)"/g)]
      .map((match) => match[1])
      .filter((src) => !src.startsWith("/assets/support.js") && !src.startsWith("/assets/lang.js")),
    structuredData: html.match(/<script type="application\/ld\+json">([\s\S]*?)<\/script>/)?.[1],
  };
});

function decode(value: string) {
  return value.replace(/&#(x[\da-f]+|\d+);|&(amp|quot|apos|lt|gt);/gi, (_, code: string, entity: string) =>
    code ? String.fromCodePoint(code[0].toLowerCase() === "x" ? parseInt(code.slice(1), 16) : Number(code))
      : ({ amp: "&", quot: '"', apos: "'", lt: "<", gt: ">" }[entity.toLowerCase()] ?? ""));
}

export function legacyParams(locale: Locale) {
  const prefix = `/${locale}/`;
  return legacyRoutes.filter((entry) => entry.source.startsWith(prefix))
    .map((entry) => ({ slug: entry.source.slice(prefix.length, -1).split("/") }));
}

export function legacyMetadata(pathname: string, locale: Locale): Metadata {
  const page = getLegacyPage(pathname);
  return {
    metadataBase: new URL(siteOrigin),
    title: page.title,
    description: page.description,
    icons: { icon: "/assets/favicon.svg" },
    alternates: { canonical: pathname, languages: page.alternates },
    openGraph: {
      type: "website", siteName: "Raye Linux", title: page.title,
      description: page.description, url: pathname,
      locale: locale === "en" ? "en_GB" : "fr_FR",
      images: [`/assets/shots/desktop-${locale}-1600.jpg`],
    },
    twitter: { card: "summary_large_image" },
  };
}

export const legacyStyles = cache(() => {
  const css = ["site.css", "v1.css"].map((name) =>
    readFileSync(path.join(process.cwd(), "public/assets", name), "utf8")
      .replace(/(^|\n)\s*(?:html|body)\s*\{[^}]*\}/g, "")
      .replace(/:root/g, ":scope")
  ).join("\n");
  return `@scope (body) to (.site-header, .site-footer, .skip-link) {\n${css}
.legacy-content { background: none; }
.legacy-content :is(p, .dl-accept li) a:not([class]) { text-decoration: underline; }
}
html[data-theme="light"] body { --accent-text: #5d22cf; }
html:not([data-theme="light"]) .legacy-content {
  --bg-base: var(--background);
  --bg-secondary: var(--surface);
  --bg-card: var(--card);
  --bg-card-hover: var(--surface-elevated);
  --fill-input-active: var(--surface);
}
html[data-theme="light"] .legacy-content {
  --bg-base: var(--background);
  --bg-secondary: var(--surface);
  --bg-card: var(--card);
  --bg-card-hover: var(--surface-elevated);
  --fill-control: var(--surface-elevated);
  --fill-control-hover: var(--line);
  --fill-input-active: var(--surface);
  --stroke-control: var(--line);
  --stroke-surface: var(--line);
  --stroke-strong: var(--subtle);
  --stroke-divider: var(--line);
  --text-primary: var(--foreground);
  --text-body: var(--foreground);
  --text-secondary: var(--muted);
  --text-tertiary: var(--subtle);
  --critical: #b91c1c;
  --success: #15803d;
  --amber: #8a5a00;
  --sec-accent: #5d22cf;
}`;
});
