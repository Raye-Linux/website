import Image from "next/image";
import {
  AppWindow,
  ArrowRight,
  BookOpen,
  Check,
  Code2,
  Download,
  Gamepad2,
  LayoutGrid,
  MessageSquare,
  Minus,
  Monitor,
  RefreshCw,
  ShieldCheck,
  Users,
} from "lucide-react";
import { messages } from "@/content/messages";
import { externalLinks, pageHref, type Locale } from "@/lib/locales";
import { ButtonLink } from "./ui";
import { StructuredData } from "./structured-data";
import { HomeReviews } from "./reviews/home-reviews";
import { DiscordCard } from "./discord-card";
import { SiteStats } from "./site-stats";
import { HomeHeaderScroll } from "./home-header-scroll";

const features = [
  { Icon: LayoutGrid, screenshot: "explorer" },
  { Icon: RefreshCw, screenshot: "settings" },
  { Icon: Gamepad2 },
  { Icon: ShieldCheck },
];

export function HomePage({ locale }: { locale: Locale }) {
  const t = messages[locale];
  const notInRayeHref = locale === "en" ? "/en/docs/not-in-raye/" : "/docs/pas-dans-raye/";
  const installDocHref = locale === "en" ? "/en/docs/installing/" : "/docs/installer/";

  return (
    <main id="main" className="home-page" tabIndex={-1}>
      <HomeHeaderScroll />
      <StructuredData locale={locale} />

      <section className="hero container" aria-labelledby="hero-title">
        <div className="hero-marks" aria-hidden="true">
          <span className="hero-mark hero-mark-desktop"><Monitor /></span>
          <span className="hero-mark hero-mark-apps"><AppWindow /></span>
          <span className="hero-mark hero-mark-games"><Gamepad2 /></span>
          <span className="hero-mark hero-mark-source"><Code2 /></span>
        </div>
        <div className="hero-stack">
          <h1 id="hero-title">
            <span>{t.hero.title[0]}</span>{" "}<span>{t.hero.title[1]}</span>
          </h1>
          <p className="hero-lead">{t.hero.body}</p>
          <div className="hero-actions">
            <ButtonLink href={pageHref("download", locale)}>
              <Download size={18} aria-hidden="true" />
              {t.download}
            </ButtonLink>
            <div className="hero-links">
              <a href={pageHref("docs", locale)}>
                <BookOpen size={16} aria-hidden="true" />
                {t.hero.docsCta}
              </a>
              <a href={pageHref("whatsNew", locale)}>
                {t.hero.whatsNewCta}
                <ArrowRight size={15} aria-hidden="true" />
              </a>
            </div>
            <p className="hero-note">{t.hero.note}</p>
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
              src={`/assets/shots/desktop-${locale}-1600.webp`}
              alt={t.hero.shotAlt}
              width={1600}
              height={1000}
              priority
              sizes="(max-width: 800px) 92vw, (max-width: 1600px) 94vw, 1360px"
            />
          </div>
          <figcaption className="hero-shot-caption">{t.hero.shotCaption}</figcaption>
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
            const { Icon, screenshot } = features[idx];
            return (
              <article className={screenshot ? "why-card why-card-feature" : "why-card"} key={item.href}>
                <div className="why-card-copy">
                  <Icon size={23} strokeWidth={1.65} aria-hidden="true" />
                  <h3>{item.title}</h3>
                  <p>{item.body}</p>
                  <a className="card-link" href={item.href}>
                    {item.link}
                    <ArrowRight size={15} aria-hidden="true" />
                  </a>
                </div>
                {screenshot && (
                  <div className="why-shot">
                    <Image
                      src={`/assets/shots/${screenshot}-${locale}-800.webp`}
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
              </ButtonLink>
              <ButtonLink variant="secondary" href={pageHref("team", locale)}>
                <Users size={16} aria-hidden="true" />
                {t.community.team}
              </ButtonLink>
            </div>
            <a className="source-link" href={externalLinks.github}>
              <Code2 size={17} aria-hidden="true" />
              {t.community.source}
            </a>
          </div>
        </div>
      </section>

      <section className="partners-section container" aria-labelledby="partners-title">
        <Image src="/assets/raye-security-256.webp" alt={t.partners.logoAlt} width={72} height={72} />
        <div>
          <h2 id="partners-title">{t.partners.title}</h2>
          <p>{t.partners.body}</p>
          <p>{t.partners.securityBody}</p>
          <div className="community-actions">
            <ButtonLink href={pageHref("partners", locale)}>{t.partners.link}</ButtonLink>
            <ButtonLink variant="secondary" href={`${pageHref("download", locale)}#security-edition`}>
              {t.partners.securityLink}
            </ButtonLink>
          </div>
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
            <span className="button-version">2.0</span>
          </ButtonLink>
          <a className="text-link" href={installDocHref}>
            {t.start.guide}
          </a>
        </div>
      </section>
    </main>
  );
}
