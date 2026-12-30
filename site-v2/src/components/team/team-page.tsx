import type { Metadata } from "next";
import { teamMessages } from "@/content/team";
import { locales, pageHref, type PageLocale } from "@/lib/locales";
import { siteOrigin } from "@/lib/metadata";
import { getTeamDirectory } from "@/lib/team/provider";
import { TeamDirectory } from "./team-directory";

// No Suspense: a streamed list arrives in hidden pieces that only a script puts in place,
// so without JavaScript, and for readers of the raw page, sections seem to be missing.
export async function TeamPage({ locale }: { locale: PageLocale }) {
  const text = teamMessages[locale];
  const result = await getTeamDirectory();
  return (
    <main id="main" className="team-page container" tabIndex={-1}>
      <header className="team-page-heading">
        <h1>{text.heading}</h1>
        <p>{text.intro}</p>
      </header>
      <TeamDirectory locale={locale} result={result} />
    </main>
  );
}

export function teamMetadata(locale: PageLocale): Metadata {
  const text = teamMessages[locale];
  return {
    metadataBase: new URL(siteOrigin),
    title: text.title,
    description: text.description,
    icons: { icon: "/assets/favicon.svg" },
    alternates: {
      canonical: pageHref("team", locale),
      languages: { fr: pageHref("team", "fr"), en: pageHref("team", "en"), "x-default": pageHref("team", "en") },
    },
    openGraph: {
      type: "website", siteName: "Raye Linux", title: text.title,
      description: text.description, url: pageHref("team", locale), locale: locales[locale].og,
    },
  };
}
