import Image from "next/image";
import type { Metadata } from "next";
import { ArrowUpRight, Mail, Monitor, ShieldCheck, Undo2 } from "lucide-react";
import { partnerContact, partnersMessages, schedule, securityEdition } from "@/content/partners";
import { locales, pageHref, type PageLocale } from "@/lib/locales";
import { siteOrigin } from "@/lib/metadata";
import { DiscordIcon, GithubIcon, TiktokIcon } from "../ui";

const pointIcons = [ShieldCheck, Undo2, Monitor];

function SecurityEdition({ locale }: { locale: PageLocale }) {
  const text = partnersMessages[locale];
  const t = text.security;
  return (
    <section id="security-edition" className="security-edition" aria-labelledby="security-edition-title">
      <div className="security-edition-head">
        <Image className="partner-logo" src={securityEdition.logo} alt={t.logoAlt} width={72} height={72} />
        <div>
          <p className="soon-badge">{t.badge}</p>
          <h2 id="security-edition-title">{securityEdition.name}</h2>
          <p className="security-edition-tagline">{t.tagline}</p>
        </div>
      </div>
      <ul className="security-edition-points">
        {t.points.map((point, index) => {
          const Icon = pointIcons[index];
          return (
            <li key={point}>
              <Icon size={20} strokeWidth={1.7} aria-hidden="true" />
              <span>{point}</span>
            </li>
          );
        })}
      </ul>
      <div className="security-edition-foot">
        <p>
          {t.madeBy[0]} <strong>{securityEdition.author}</strong>{t.madeBy[1]} {t.status}
        </p>
        <a className="button button-secondary" href={securityEdition.github} target="_blank" rel="noopener noreferrer">
          <GithubIcon size={18} />
          {t.github}
          <span className="visually-hidden"> {text.newTab}</span>
        </a>
      </div>
    </section>
  );
}

export function PartnersPage({ locale }: { locale: PageLocale }) {
  const text = partnersMessages[locale];
  const t = text.partner;
  return (
    <main id="main" className="partners-page container" tabIndex={-1}>
      <header className="partners-heading">
        <h1>{text.heading}</h1>
        <p>{text.intro}</p>
      </header>

      <section className="partner-card" aria-labelledby="schedule-title">
        <div className="partner-card-main">
          <div className="partner-card-head">
            <Image className="partner-logo" src={schedule.logo} alt={t.logoAlt} width={88} height={88} priority />
            <div>
              <p className="partner-kind">{t.kind}</p>
              <h2 id="schedule-title">{schedule.name}</h2>
            </div>
          </div>
          <p className="partner-tagline">{t.tagline}</p>
          <p className="partner-run-by">
            {t.runBy} <a href="#security-edition">{t.runByLink}</a>.
          </p>
          <div className="partner-actions">
            <a className="button button-discord" href={schedule.discord} target="_blank" rel="noopener noreferrer">
              <DiscordIcon size={18} />
              {t.discord}
              <ArrowUpRight size={16} aria-hidden="true" />
              <span className="visually-hidden"> {text.newTab}</span>
            </a>
            <a className="button button-secondary" href={schedule.tiktok} target="_blank" rel="noopener noreferrer">
              <TiktokIcon size={16} />
              {t.tiktok}
              <span className="visually-hidden"> {text.newTab}</span>
            </a>
          </div>
        </div>
        <div className="partner-card-topics">
          <h3>{t.topicsTitle}</h3>
          <ul className="topic-chips">
            {t.topics.map((topic) => <li key={topic}>{topic}</li>)}
          </ul>
        </div>
      </section>

      <SecurityEdition locale={locale} />

      {[text.support, text.listed].map((group, index) => (
        <section className="partner-group" key={group.title} aria-labelledby={`partner-group-${index}`}>
          <h2 id={`partner-group-${index}`}>{group.title}</h2>
          <ul>
            {group.entries.map((entry) => (
              <li key={entry.name}>
                <h3>
                  <a href={entry.href} target="_blank" rel="noopener noreferrer">
                    {entry.name}
                    <ArrowUpRight size={16} aria-hidden="true" />
                    <span className="visually-hidden"> {text.newTab}</span>
                  </a>
                </h3>
                <p>{entry.text}</p>
              </li>
            ))}
          </ul>
        </section>
      ))}

      <section className="partner-become" aria-labelledby="become-title">
        <div>
          <h2 id="become-title">{text.become.title}</h2>
          <p>{text.become.body}</p>
        </div>
        <a className="button button-secondary" href={`mailto:${partnerContact}`}>
          <Mail size={17} aria-hidden="true" />
          {partnerContact}
        </a>
      </section>
    </main>
  );
}

export function partnersMetadata(locale: PageLocale): Metadata {
  const text = partnersMessages[locale];
  return {
    metadataBase: new URL(siteOrigin),
    title: text.title,
    description: text.description,
    icons: { icon: "/assets/favicon.svg" },
    alternates: {
      canonical: pageHref("partners", locale),
      languages: { fr: pageHref("partners", "fr"), en: pageHref("partners", "en"), "x-default": pageHref("partners", "en") },
    },
    openGraph: {
      type: "website", siteName: "Raye Linux", title: text.title,
      description: text.description, url: pageHref("partners", locale), locale: locales[locale].og,
      images: [`/assets/shots/desktop-${locale}-1600.jpg`],
    },
    twitter: { card: "summary_large_image" },
  };
}
