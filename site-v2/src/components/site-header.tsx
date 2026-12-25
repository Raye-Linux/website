import { Code2, MessageSquare } from "lucide-react";
import { messages } from "@/content/messages";
import { getSearchIndex } from "@/lib/docs";
import { externalLinks, leadsToEnglish, pageHref, pageLocale, reviewsReturn, type Locale, type PageKey } from "@/lib/locales";
import { Brand, DiscordIcon, InEnglish } from "./ui";
import { MobileNav } from "./mobile-nav";
import { LanguageMenu } from "./language-menu";
import { ThemeToggle } from "./theme-toggle";
import { DocsSearch } from "./docs-search";
import { AccountButton } from "./reviews/account-button";
import { SIGN_UP, signInHref } from "@/lib/account-links";

export function SiteHeader({ locale }: { locale: Locale }) {
  const t = messages[locale];
  const searchItems = getSearchIndex(pageLocale(locale));
  const link = (page: PageKey, label: string, className?: string) =>
    ({ href: pageHref(page, locale), label, className, english: leadsToEnglish(page, locale) });
  const links = [
    link("docs", t.nav.docs),
    link("whatsNew", t.nav.whatsNew),
    link("reviews", t.nav.reviews),
    link("team", t.nav.team),
    link("community", t.nav.community),
    link("download", t.nav.download),
    link("donate", t.nav.donate, "nav-donate"),
  ];

  return (
    <>
      <a className="skip-link" href="#main">{t.skip}</a>
      <header className="site-header">
        <div className="header-inner">
          <Brand locale={locale} label={t.home} />
          <nav className="desktop-nav" aria-label={t.nav.label}>
            {links.map((link) => (
              <a key={link.href} href={link.href} className={link.className} hrefLang={link.english ? "en" : undefined}>
                {link.label}
                {link.english && <InEnglish locale={locale} short />}
              </a>
            ))}
          </nav>
          <div className="header-actions">
            <DocsSearch
              items={searchItems}
              resultsLang={pageLocale(locale)}
              labels={{
                button: t.nav.search,
                placeholder: t.nav.searchPlaceholder,
                empty: t.nav.searchEmpty,
                hint: t.nav.searchHint,
                close: t.nav.close,
              }}
            />
            <div className="header-tools">
              <a
                className="header-discord"
                href={externalLinks.discord}
                target="_blank"
                rel="noopener noreferrer"
                title={t.discord.join}
              >
                <DiscordIcon size={17} />
                <span>{t.discord.name}</span>
                <span className="visually-hidden"> {t.discord.newTab}</span>
              </a>
              <a
                className="icon-button"
                href={externalLinks.community}
                aria-label={t.community.openCommunity}
                title={t.community.openCommunity}
              >
                <MessageSquare size={17} aria-hidden="true" />
              </a>
              <a
                className="icon-button"
                href={externalLinks.github}
                aria-label={t.nav.github}
                title={t.nav.github}
              >
                <Code2 size={17} aria-hidden="true" />
              </a>
              <ThemeToggle lightLabel={t.nav.lightTheme} darkLabel={t.nav.darkTheme} />
              <LanguageMenu locale={locale} label={t.nav.language} />
            </div>
            <AccountButton labels={{ signIn: t.nav.signIn, signUp: t.nav.signUp, signOut: t.nav.signOut }} />
          </div>
          <MobileNav label={t.nav.menu}>
            <nav aria-label={t.nav.label}>
              {links.map((link) => (
                <a key={link.href} href={link.href} className={link.className} hrefLang={link.english ? "en" : undefined}>
                  {link.label}
                  {link.english && <InEnglish locale={locale} />}
                </a>
              ))}
              <a className="mobile-discord" href={externalLinks.discord} target="_blank" rel="noopener noreferrer">
                <DiscordIcon size={18} />
                {t.discord.join}
                <span className="visually-hidden"> {t.discord.newTab}</span>
              </a>
              <a href={externalLinks.community}>{t.community.openCommunity}</a>
              <a href={externalLinks.github}>{t.nav.github}</a>
              <a href={signInHref(reviewsReturn[locale])}>{t.nav.signIn}</a>
              <a href={SIGN_UP}>{t.nav.signUp}</a>
            </nav>
          </MobileNav>
        </div>
      </header>
    </>
  );
}
