import Script from "next/script";
import { getLegacyPage, legacyStyles } from "@/lib/legacy";

export function LegacyPage({ pathname }: { pathname: string }) {
  const page = getLegacyPage(pathname);

  return (
    <>
      <style dangerouslySetInnerHTML={{ __html: legacyStyles() }} />
      <div className={`legacy-content ${page.classes}`}>
        <main
          id="main"
          tabIndex={-1}
          className={page.mainClass}
          dangerouslySetInnerHTML={{ __html: page.content }}
        />
      </div>
      {page.structuredData && (
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: page.structuredData }} />
      )}
      {page.scripts.map((src) => <Script key={src} src={src} strategy="afterInteractive" />)}
    </>
  );
}
