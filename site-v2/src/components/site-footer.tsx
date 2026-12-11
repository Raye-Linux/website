import { messages } from "@/content/messages";
import { externalLinks, pageHref, type Locale } from "@/lib/locales";
import { Brand, DiscordIcon } from "./ui";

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
              <a href={externalLinks.github}>GitHub</a>
              <a className="inline-flex items-center gap-1.5" href={externalLinks.community}>
                Raye Community
              </a>
              <a
                className="inline-flex items-center gap-1.5"
                href={externalLinks.discord}
                target="_blank"
                rel="noopener noreferrer"
              >
                <DiscordIcon size={15} />
                Discord
                <span className="visually-hidden"> {t.discord.newTab}</span>
              </a>
              <a href={externalLinks.youtube} target="_blank" rel="noopener noreferrer">
                YouTube
                <span className="visually-hidden"> {t.discord.newTab}</span>
              </a>
              <a href={externalLinks.tiktok} target="_blank" rel="noopener noreferrer">
                TikTok
                <span className="visually-hidden"> {t.discord.newTab}</span>
              </a>
            </div>
          </div>
          {t.footer.groups.map((group) => (
            <nav key={group.title} aria-label={group.title}>
              <h2>{group.title}</h2>
              <ul>
                {group.links.map((link) => (
                  <li key={link.page}>
                    <a href={pageHref(link.page, locale)}>{link.label}</a>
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
              <a key={link.page} href={pageHref(link.page, locale)}>{link.label}</a>
            ))}
          </div>
          <p>{t.footer.note}</p>
        </div>
      </div>
    </footer>
  );
}
