import { messages } from "@/content/messages";
import { externalLinks, locales, pageLocale, type Locale } from "@/lib/locales";
import { siteOrigin } from "@/lib/metadata";

export function StructuredData({ locale }: { locale: Locale }) {
  const data = {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Organization",
        "@id": `${siteOrigin}/#organization`,
        name: "Raye Linux",
        url: siteOrigin,
        logo: `${siteOrigin}/assets/raye-mark.svg`,
        sameAs: [externalLinks.github, externalLinks.discord, externalLinks.youtube, externalLinks.tiktok],
      },
      {
        "@type": "WebSite",
        "@id": `${siteOrigin}/#website`,
        name: "Raye Linux",
        url: siteOrigin,
        inLanguage: Object.keys(locales),
      },
      {
        "@type": "SoftwareApplication",
        name: "Raye Linux",
        description: messages[locale].description,
        applicationCategory: "OperatingSystem",
        operatingSystem: "Linux",
        softwareVersion: "3.0",
        isAccessibleForFree: true,
        offers: { "@type": "Offer", price: "0", priceCurrency: "CAD" },
        url: `${siteOrigin}${locales[locale].home}`,
        screenshot: `${siteOrigin}/assets/shots/desktop-${pageLocale(locale)}-1600.jpg`,
        publisher: { "@id": `${siteOrigin}/#organization` },
      },
    ],
  };

  return (
    <script
      type="application/ld+json"
      dangerouslySetInnerHTML={{ __html: JSON.stringify(data).replace(/</g, "\\u003c") }}
    />
  );
}
