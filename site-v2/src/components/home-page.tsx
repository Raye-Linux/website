import Image from "next/image";
import {
  ArrowRight,
  BookOpen,
  Check,
  Code2,
  Download,
  MessageSquare,
  Minus,
  Users,
} from "lucide-react";
import { messages } from "@/content/messages";
import { externalLinks, pageHref, pageLocale, type Locale } from "@/lib/locales";
import { ButtonLink, InEnglish } from "./ui";
import { StructuredData } from "./structured-data";
import { HomeReviews } from "./reviews/home-reviews";
import { DiscordCard } from "./discord-card";
import { SiteStats } from "./site-stats";
import { HomeHeaderScroll } from "./home-header-scroll";
import { shotText } from "@/lib/hero-shot";
import { holidayGreeting, isHolidaySeason } from "@/lib/season";
import { Snow } from "./snow";
import { HolidayGreeting } from "./holiday-greeting";

const featureShots = ["explorer", "settings"];

export function HomePage({ locale }: { locale: Locale }) {
  const t = messages[locale];
  const shotLocale = pageLocale(locale);
  const notInRayeHref = shotLocale === "en" ? "/en/docs/not-in-raye/" : "/fr/docs/pas-dans-raye/";
  const holidays = isHolidaySeason();
  const installDocHref = shotLocale === "en" ? "/en/docs/installing/" : "/fr/docs/installer/";

  return (
    <main id="main" className="home-page" tabIndex={-1}>
      <HomeHeaderScroll />
      <StructuredData locale={locale} />
      {holidays && <Snow />}

      <section className="hero container" aria-labelledby="hero-title">
        <div className="hero-stack">
          <div>
            {holidays && <HolidayGreeting {...holidayGreeting(locale)} />}
            <h1 id="hero-title">
              <span>{t.hero.title[0]}</span>{" "}<span>{t.hero.title[1]}</span>
            </h1>
          </div>
          <div className="hero-side">
            <p className="hero-lead">{t.hero.body}</p>
          <div className="hero-actions">
            <ButtonLink href={pageHref("download", locale)}>
              <Download size={18} aria-hidden="true" />
              {t.download}
              <InEnglish locale={locale} short />
            </ButtonLink>
            <ButtonLink variant="secondary" href={pageHref("team", locale)}>
              <Users size={18} aria-hidden="true" />
              {t.community.team}
              <InEnglish locale={locale} short />
            </ButtonLink>
            <div className="hero-links">
              <a href={pageHref("docs", locale)}>
                <BookOpen size={16} aria-hidden="true" />
                {t.hero.docsCta}
                <InEnglish locale={locale} />
              </a>
              <a href={pageHref("whatsNew", locale)}>
                {t.hero.whatsNewCta}
                <InEnglish locale={locale} />
                <ArrowRight size={15} aria-hidden="true" />
              </a>
            </div>
            <p className="hero-note">{t.hero.note}</p>
          </div>
          </div>
        </div>

        <figure className="hero-shot">
          <div className="screenshot-frame">
            <div className="hero-shot-bar" aria-hidden="true">
              <Image src="/assets/raye-mark.svg" alt="" width={18} height={18} />
              <span>Raye Linux</span>
            </div>
            <Image
              className="desktop-image"
              src={`/assets/shots/desktop-${shotLocale}-1600.webp`}
              alt={shotText(t.hero.shotAlt, locale)}
              width={1600}
              height={1000}
              priority
              sizes="(max-width: 800px) 92vw, (max-width: 1600px) 94vw, 1360px"
            />
          </div>
          <figcaption className="hero-shot-caption">{shotText(t.hero.shotCaption, locale)}</figcaption>
        </figure>
        <div className="hero-proof"><SiteStats locale={locale} /></div>
      </section>

      <HomeReviews locale={locale} />

      <section id="why" className="why-section container" aria-labelledby="why-title">
        <div className="section-head">
          <h2 id="why-title">{t.why.title}</h2>
        </div>
        <div className="why-grid">
          {t.why.items.map((item, idx) => {
            const screenshot = featureShots[idx];
            return (
              <article className={screenshot ? "why-card why-card-feature" : "why-card"} key={item.href}>
                <div className="why-card-copy">
                  <h3>{item.title}</h3>
                  <p>{item.body}</p>
                  <a className="card-link" href={item.href}>
                    {item.link}
                    <InEnglish locale={locale} />
                    <ArrowRight size={15} aria-hidden="true" />
                  </a>
                </div>
                {screenshot && (
                  <div className="why-shot">
                    <Image
                      src={`/assets/shots/${screenshot}-${shotLocale}-800.webp`}
                      alt=""
                      width={800}
                      height={500}
                    />
                  </div>
                )}
              </article>
            );
          })}
        </div>
      </section>

      <section id="fit" className="fit-section" aria-labelledby="fit-title">
        <div className="container">
          <div className="section-head">
            <h2 id="fit-title">{t.fit.title}</h2>
            <p className="section-sub">{t.fit.intro}</p>
          </div>
          <div className="fit-grid">
            <div className="fit-column fit-good">
              <h3>{t.fit.goodTitle}</h3>
              <ul>
                {t.fit.good.map((line) => (
                  <li key={line}>
                    <Check size={18} aria-hidden="true" className="fit-icon-good" />
                    <span>{line}</span>
                  </li>
                ))}
              </ul>
            </div>
            <div className="fit-column fit-elsewhere">
              <h3>{t.fit.elsewhereTitle}</h3>
              <ul>
                {t.fit.elsewhere.map((line) => (
                  <li key={line}>
                    <Minus size={18} aria-hidden="true" className="fit-icon-other" />
                    <span>{line}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
          <div className="fit-footer">
            <a className="card-link" href={notInRayeHref}>
              {t.fit.docsLink}
              <InEnglish locale={locale} />
              <ArrowRight size={15} aria-hidden="true" />
            </a>
          </div>
        </div>
      </section>

      <section className="community-section" aria-labelledby="community-title">
        <div className="container community-grid">
          <div>
            <h2 id="community-title">{t.community.title}</h2>
            <DiscordCard locale={locale} />
          </div>
          <div className="community-copy">
            <p>{t.community.body}</p>
            <div className="community-actions">
              <ButtonLink href={externalLinks.community}>
                <MessageSquare size={17} aria-hidden="true" />
                {t.community.openCommunity}
              </ButtonLink>
              <ButtonLink variant="secondary" href={pageHref("join", locale)}>
                {t.community.contribute}
                <InEnglish locale={locale} short />
              </ButtonLink>
            </div>
            <div className="community-links">
              <a className="source-link" href={pageHref("team", locale)}>
                <Users size={17} aria-hidden="true" />
                {t.community.team}
                <InEnglish locale={locale} />
              </a>
              <a className="source-link" href={externalLinks.github}>
                <Code2 size={17} aria-hidden="true" />
                {t.community.source}
              </a>
            </div>
          </div>
        </div>
      </section>

      <section className="partners-section container" aria-labelledby="partners-title">
        <div className="partners-band">
          <Image className="partner-logo" src="/assets/raye-security-256.webp" alt={t.partners.logoAlt} width={64} height={64} />
          <div className="partners-band-copy">
            <h2 id="partners-title">{t.partners.title}</h2>
            <p>{t.partners.body}</p>
          </div>
          <ButtonLink variant="secondary" href={pageHref("partners", locale)}>
            {t.partners.link}
            <InEnglish locale={locale} short />
            <ArrowRight size={16} aria-hidden="true" />
          </ButtonLink>
        </div>
      </section>

      <section className="start-section container" aria-labelledby="start-title">
        <div>
          <h2 id="start-title">{t.start.title}</h2>
          <p>{t.start.body}</p>
        </div>
        <div className="start-actions">
          <ButtonLink href={pageHref("download", locale)}>
            <Download size={19} aria-hidden="true" />
            {t.download}
            <InEnglish locale={locale} short />
          </ButtonLink>
          <a className="text-link" href={installDocHref}>
            {t.start.guide}
            <InEnglish locale={locale} />
          </a>
        </div>
      </section>
    </main>
  );
}
