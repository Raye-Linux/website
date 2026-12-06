import { ChevronDown, Download } from "lucide-react";
import { messages } from "@/content/messages";
import { locales, pageHref, type Locale } from "@/lib/locales";
import { Brand, ButtonLink } from "./ui";
import { MobileNav } from "./mobile-nav";
import { LanguageLink } from "./language-link";

export function SiteHeader({ locale }: { locale: Locale }) {
  const t = messages[locale];
  const links = [
    { href: `${locales[locale].home}#desktop`, label: t.nav.discover },
    { href: pageHref("windows", locale), label: t.nav.apps },
    { href: pageHref("install", locale), label: t.nav.guide },
  ];

  const communityNavigation = (
    <details className="community-nav">
      <summary>{t.nav.community}<ChevronDown size={14} aria-hidden="true" /></summary>
      <div className="community-nav-links">
        <a href={pageHref("community", locale)}>{t.nav.community}</a>
        <a href={pageHref("team", locale)}>{t.nav.team}</a>
      </div>
    </details>
  );

  return (
    <>
      <a className="skip-link" href="#main">{t.skip}</a>
      <header className="site-header">
        <div className="container header-inner">
          <Brand locale={locale} label={t.home} />
          <nav className="desktop-nav" aria-label={t.nav.label}>
            {links.map((link) => <a key={link.href} href={link.href}>{link.label}</a>)}
            {communityNavigation}
          </nav>
          <div className="header-actions">
            <LanguageLink locale={locale} label={t.nav.language} />
            <ButtonLink className="header-download" href={pageHref("download", locale)}>
              <Download size={16} aria-hidden="true" />{t.download}
            </ButtonLink>
          </div>
          <MobileNav label={t.nav.menu}>
            <nav aria-label={t.nav.label}>
              {links.map((link) => <a key={link.href} href={link.href}>{link.label}</a>)}
              {communityNavigation}
              <a href={pageHref("download", locale)}>{t.download}</a>
            </nav>
          </MobileNav>
        </div>
      </header>
    </>
  );
}
