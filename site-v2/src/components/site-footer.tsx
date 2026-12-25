import { messages } from "@/content/messages";
import { externalLinks, leadsToEnglish, pageHref, type Locale } from "@/lib/locales";
import { MessagesSquare } from "lucide-react";
import { Brand, DiscordIcon, InEnglish, GithubIcon, TiktokIcon, YoutubeIcon } from "./ui";

export function SiteFooter({ locale }: { locale: Locale }) {
  const t = messages[locale];

  return (
    <footer className="site-footer">
      <div className="container">
        <div className="footer-main">
          <div className="footer-brand">
            <Brand locale={locale} label={t.home} />
            <p>{t.footer.tagline}</p>
            <a href="mailto:bonjour@rayelinux.com">{t.footer.contact}</a>
            <div className="footer-social">
              {[
                { href: externalLinks.github, label: "GitHub", icon: <GithubIcon size={19} /> },
                { href: externalLinks.community, label: "Raye Community", icon: <MessagesSquare size={19} aria-hidden="true" />, sameTab: true },
                { href: externalLinks.discord, label: "Discord", icon: <DiscordIcon size={19} /> },
                { href: externalLinks.youtube, label: "YouTube", icon: <YoutubeIcon size={19} /> },
                { href: externalLinks.tiktok, label: "TikTok", icon: <TiktokIcon size={18} /> },
              ].map((link) => (
                <a
                  key={link.label}
                  className="social-icon"
                  href={link.href}
                  title={link.label}
                  {...(link.sameTab ? {} : { target: "_blank", rel: "noopener noreferrer" })}
                >
                  {link.icon}
                  <span className="visually-hidden">
                    {link.label}
                    {link.sameTab ? "" : ` ${t.discord.newTab}`}
                  </span>
                </a>
              ))}
            </div>
          </div>
          {t.footer.groups.map((group) => (
            <nav key={group.title} aria-label={group.title}>
              <h2>{group.title}</h2>
              <ul>
                {group.links.map((link) => (
                  <li key={link.page}>
                    <a href={pageHref(link.page, locale)} hrefLang={leadsToEnglish(link.page, locale) ? "en" : undefined}>
                      {link.label}
                      {leadsToEnglish(link.page, locale) && <InEnglish locale={locale} short />}
                    </a>
                  </li>
                ))}
              </ul>
            </nav>
          ))}
        </div>
        <div className="footer-bottom">
          <p>© 2026 Raye Linux</p>
          <div>
            {t.footer.legal.map((link) => (
              <a key={link.page} href={pageHref(link.page, locale)} hrefLang={leadsToEnglish(link.page, locale) ? "en" : undefined}>
                {link.label}
                {leadsToEnglish(link.page, locale) && <InEnglish locale={locale} short />}
              </a>
            ))}
            <a href={t.footer.distroscope.href} rel="noopener">{t.footer.distroscope.label}</a>
          </div>
          <p>{t.footer.note}{t.englishLegend && ` ${t.englishLegend}`}</p>
        </div>
      </div>
    </footer>
  );
}
