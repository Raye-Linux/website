import type { ReactNode } from "react";
import type { Viewport } from "next";
import { SiteHeader } from "./site-header";
import { SiteFooter } from "./site-footer";
import type { Locale } from "@/lib/locales";
import "@/app/globals.css";

export const siteViewport: Viewport = { themeColor: "#141318", colorScheme: "dark" };
export function SiteShell({ locale, children }: { locale: Locale; children: ReactNode }) {
  return <html lang={locale}><body><SiteHeader locale={locale} />{children}<SiteFooter locale={locale} /></body></html>;
}
