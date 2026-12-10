import type { Metadata } from "next";
import { reviewMessages } from "@/content/reviews";
import { locales, pageHref, type Locale } from "@/lib/locales";
import { siteOrigin } from "@/lib/metadata";
import { ReviewsBoard } from "./reviews-board";

export function ReviewsPage({ locale }: { locale: Locale }) {
  const t = reviewMessages[locale];
  return (
    <main id="main" className="team-page container" tabIndex={-1}>
      <header className="team-page-heading">
        <h1>{t.heading}</h1>
        <p>{t.intro}</p>
      </header>
      <ReviewsBoard locale={locale} path={pageHref("reviews", locale)} />
    </main>
  );
}

export function reviewsMetadata(locale: Locale): Metadata {
  const t = reviewMessages[locale];
  return {
    metadataBase: new URL(siteOrigin),
    title: t.title,
    description: t.description,
    icons: { icon: "/assets/favicon.svg" },
    alternates: {
      canonical: pageHref("reviews", locale),
      languages: { fr: pageHref("reviews", "fr"), en: pageHref("reviews", "en"), "x-default": pageHref("reviews", "en") },
    },
    openGraph: {
      type: "website", siteName: "Raye Linux", title: t.title,
      description: t.description, url: pageHref("reviews", locale), locale: locales[locale].og,
    },
  };
}
