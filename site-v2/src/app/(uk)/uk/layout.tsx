import { SiteShell, siteViewport } from "@/components/site-shell";
export const viewport = siteViewport;
export default function UkrainianLayout({ children }: { children: React.ReactNode }) {
  return <SiteShell locale="uk">{children}</SiteShell>;
}
