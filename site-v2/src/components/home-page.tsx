import Image from "next/image";
import { AppWindow, Check, Code2, Cpu, Download, MessageSquare, RefreshCw } from "lucide-react";
import { messages } from "@/content/messages";
import { externalLinks, pageHref, type Locale } from "@/lib/locales";
import { DesktopGallery } from "./desktop-gallery";
import { ButtonLink, Eyebrow } from "./ui";
import { StructuredData } from "./structured-data";

const featureIcons = [AppWindow, RefreshCw, Cpu];

export function HomePage({ locale }: { locale: Locale }) {
  const t = messages[locale];

  return (
    <main id="main" tabIndex={-1}>
      <StructuredData locale={locale} />
      <section className="hero container" aria-labelledby="hero-title">
        <div className="hero-intro">
          <h1 id="hero-title">
            {t.hero.title}
          </h1>
          <div className="hero-copy">
            <p>{t.hero.body}</p>
            <div className="hero-actions">
              <ButtonLink href={pageHref("download", locale)}>
                <Download size={18} aria-hidden="true" />{t.download}
              </ButtonLink>
              <a className="text-link" href="#desktop">{t.hero.explore}</a>
            </div>
            <p className="hero-note">{t.hero.note}</p>
          </div>
        </div>
        <DesktopGallery locale={locale} text={t.gallery} />
        <ul className="product-facts">
          {t.facts.map((fact) => (
            <li key={fact}><Check size={17} aria-hidden="true" />{fact}</li>
          ))}
        </ul>
      </section>

      <section id="desktop" className="familiar-section" aria-labelledby="familiar-title">
        <div className="container familiar-grid">
          <div className="familiar-copy">
            <Eyebrow>{t.familiar.eyebrow}</Eyebrow>
            <h2 id="familiar-title">{t.familiar.title}</h2>
            <p>{t.familiar.body}</p>
            <div className="shortcut">
              <span><kbd>Win</kbd> + <kbd>E</kbd></span>
              <span>{t.familiar.shortcut}</span>
            </div>
            <a className="text-link" href={pageHref("desktop", locale)}>
              {t.familiar.link}
            </a>
          </div>
          <figure className="explorer-figure">
            <Image
              src={`/assets/shots/explorer-${locale}-1600.webp`}
              alt={t.familiar.alt}
              width={1600}
              height={1000}
              sizes="(max-width: 800px) 92vw, 65vw"
            />
          </figure>
        </div>
      </section>

      <section className="practical-section container" aria-labelledby="practical-title">
        <div className="section-intro">
          <div>
            <Eyebrow>{t.practical.eyebrow}</Eyebrow>
            <h2 id="practical-title">{t.practical.title}</h2>
          </div>
          <p>{t.practical.intro}</p>
        </div>
        <div className="feature-list">
          {t.practical.items.map((item, index) => {
            const Icon = featureIcons[index];
            return (
              <article className="feature-row" key={item.page}>
                <div className="feature-title">
                  <Icon size={24} strokeWidth={1.5} aria-hidden="true" />
                  <h3>{item.title}</h3>
                </div>
                <p>{item.body}</p>
                <a className="text-link" href={pageHref(item.page, locale)}>
                  {item.link}
                </a>
              </article>
            );
          })}
        </div>
      </section>

      <section className="community-section" aria-labelledby="community-title">
        <div className="container community-grid">
          <div>
            <Eyebrow>{t.community.eyebrow}</Eyebrow>
            <h2 id="community-title">{t.community.title}</h2>
          </div>
          <div className="community-copy">
            <p>{t.community.body}</p>
            <div className="flex flex-wrap gap-3">
              <ButtonLink variant="secondary" href={externalLinks.community}>
                <MessageSquare size={18} aria-hidden="true" />{t.community.discord}
              </ButtonLink>
              <ButtonLink variant="secondary" href={pageHref("join", locale)}>
                {t.community.contribute}
              </ButtonLink>
            </div>
            <a className="source-link" href={externalLinks.github}>
              <Code2 size={18} aria-hidden="true" />{t.community.source}
            </a>
          </div>
        </div>
      </section>

      <section className="start-section container" aria-labelledby="start-title">
        <div>
          <Eyebrow>{t.start.eyebrow}</Eyebrow>
          <h2 id="start-title">{t.start.title}</h2>
          <p>{t.start.body}</p>
        </div>
        <div className="start-actions">
          <ButtonLink href={pageHref("download", locale)}>
            <Download size={19} aria-hidden="true" />{t.download}
            <span className="button-version">1.0</span>
          </ButtonLink>
          <a className="text-link" href={pageHref("install", locale)}>
            {t.start.guide}
          </a>
        </div>
      </section>
    </main>
  );
}
