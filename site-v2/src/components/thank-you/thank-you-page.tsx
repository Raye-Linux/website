import type { Metadata } from "next";
import { Download } from "lucide-react";
import { thankYouMessages } from "@/content/thank-you";
import { externalLinks, pageHref, routes, type PageLocale } from "@/lib/locales";
import { siteOrigin } from "@/lib/metadata";
import { ButtonLink, DiscordIcon } from "../ui";

export function ThankYouPage({ locale }: { locale: PageLocale }) {
  const text = thankYouMessages[locale];
  return (
    <main id="main" className="partners-page container" tabIndex={-1}>
      <header className="partners-heading">
        <h1>{text.heading}</h1>
        <p>{text.support}</p>
        <p>{text.access}</p>
        <p><a className="text-link" href="https://hcb.hackclub.com/raye-linux">{text.transparency}</a></p>
      </header>
      <div className="partner-actions">
        <ButtonLink href={pageHref("download", locale)}>
          <Download size={18} aria-hidden="true" />
          {text.download}
        </ButtonLink>
        <a className="button button-discord" href={externalLinks.discord}>
          <DiscordIcon />
          {text.discord}
        </a>
      </div>
    </main>
  );
}

export function thankYouMetadata(locale: PageLocale): Metadata {
  const text = thankYouMessages[locale];
  return {
    metadataBase: new URL(siteOrigin),
    title: `${text.heading} | Raye Linux`,
    description: text.support,
    robots: { index: false },
    icons: { icon: "/assets/favicon.svg" },
    alternates: {
      canonical: pageHref("thankYou", locale),
      languages: { ...routes.thankYou, "x-default": routes.thankYou.en },
    },
  };
}
