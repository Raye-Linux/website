import { SiteShell, siteViewport } from "@/components/site-shell";
export const viewport = siteViewport;
export default function RussianLayout({ children }: { children: React.ReactNode }) {
  return <SiteShell locale="ru">{children}</SiteShell>;
}
