import Image from "next/image";
import type { Metadata } from "next";
import { donateMessages } from "@/content/donate";
import { pageHref, routes, type PageLocale } from "@/lib/locales";
import { siteOrigin } from "@/lib/metadata";
import styles from "./donate.module.css";

const graphUrl = "https://graph.hcb.hackclub.com/raye-linux";
const donationUrl = "https://hcb.hackclub.com/donations/start/raye-linux";

export function DonatePage({ locale }: { locale: PageLocale }) {
  const text = donateMessages[locale];
  return (
    <main id="main" className="partners-page container" tabIndex={-1}>
      <div className={styles.layout}>
        <header className="partners-heading">
          <h1>{text.heading}</h1>
          <p>{text.intro}</p>
          <p>{text.access}</p>
          <p>{text.expenses} <a className="text-link" href="https://hcb.hackclub.com/raye-linux">{text.transparency}</a></p>
          <div className="partner-actions">
            <a className="button button-secondary" href={donationUrl}>{text.open}</a>
          </div>
        </header>
        <iframe
          className={styles.form}
          src={donationUrl}
          title={text.form}
          name="donateFrame"
          scrolling="yes"
          height={512}
          allowFullScreen
        />
      </div>
      <a className={styles.graph} href={graphUrl}>
        <Image src={graphUrl} alt={text.graph} width={1152} height={88} unoptimized />
      </a>
    </main>
  );
}

export function donateMetadata(locale: PageLocale): Metadata {
  const text = donateMessages[locale];
  return {
    metadataBase: new URL(siteOrigin),
    title: `${text.heading} | Raye Linux`,
    description: text.intro,
    icons: { icon: "/assets/favicon.svg" },
    alternates: {
      canonical: pageHref("donate", locale),
      languages: { ...routes.donate, "x-default": routes.donate.en },
    },
  };
}
