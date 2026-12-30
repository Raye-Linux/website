import type { NextConfig } from "next";
import legacyRoutes from "./src/content/legacy-routes.json";

const frenchLegacyUnprefixed = legacyRoutes
  .filter(route => route.source.startsWith("/fr/"))
  .map(route => ({
    old: route.source.slice(3),
    next: route.source,
  }));

const nextConfig: NextConfig = {
  output: "standalone",
  trailingSlash: true,
  poweredByHeader: false,
  images: { unoptimized: true },
  redirects: async () => [
    // Historical unprefixed French routes now live under /fr/
    { source: "/docs", destination: "/fr/docs/", permanent: true },
    { source: "/docs/:path*", destination: "/fr/docs/:path*/", permanent: true },
    { source: "/don", destination: "/fr/don/", permanent: true },
    { source: "/equipe", destination: "/fr/equipe/", permanent: true },
    { source: "/merci", destination: "/fr/merci/", permanent: true },
    { source: "/partenaires", destination: "/fr/partenaires/", permanent: true },
    { source: "/avis", destination: "/fr/#avis", permanent: true },
    { source: "/avis/index.html", destination: "/fr/#avis", permanent: true },
    { source: "/fr/avis", destination: "/fr/#avis", permanent: true },
    { source: "/fr/avis/index.html", destination: "/fr/#avis", permanent: true },
    { source: "/fr/reviews", destination: "/fr/#avis", permanent: true },
    { source: "/rejoindre/beta-publique", destination: "/fr/insider/", permanent: true },
    { source: "/rejoindre/beta-publique/index.html", destination: "/fr/insider/", permanent: true },
    { source: "/fr/rejoindre/beta-publique", destination: "/fr/insider/", permanent: true },
    { source: "/fr/rejoindre/beta-publique/index.html", destination: "/fr/insider/", permanent: true },
    ...frenchLegacyUnprefixed.flatMap(({ old, next }) => [
      { source: old.slice(0, -1), destination: next, permanent: true },
      { source: `${old}index.html`, destination: next, permanent: true },
    ]),
    // English & other language shortcuts and legacy aliases
    { source: "/download", destination: "/en/download/", permanent: true },
    { source: "/roadmap", destination: "/en/whats-new/", permanent: true },
    { source: "/en/reviews", destination: "/en/#reviews", permanent: true },
    { source: "/en/reviews/index.html", destination: "/en/#reviews", permanent: true },
    { source: "/en/join/public-beta", destination: "/en/insider/", permanent: true },
    { source: "/en/join/public-beta/index.html", destination: "/en/insider/", permanent: true },
    ...["ru", "uk"].flatMap(lang => [
      { source: `/${lang}/reviews`, destination: `/${lang}/#reviews`, permanent: true },
      { source: `/${lang}/index.html`, destination: `/${lang}/`, permanent: true },
    ]),
    { source: "/index.html", destination: "/", permanent: true },
    { source: "/en/index.html", destination: "/en/", permanent: true },
    { source: "/fr/index.html", destination: "/fr/", permanent: true },
    ...legacyRoutes.map(route => ({ source: `${route.source}index.html`, destination: route.source, permanent: true })),
  ],
  rewrites: async () => ({
    beforeFiles: [],
    afterFiles: [],
    fallback: legacyRoutes,
  }),
  headers: async () => [
    { source: "/:path*", headers: [
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
      { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
    ] },
    { source: "/legacy/:path*", headers: [{ key: "X-Robots-Tag", value: "noindex" }] },
  ],
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
