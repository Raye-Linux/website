import { cp, mkdir, readdir, readFile, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";

const root = fileURLToPath(new URL("../", import.meta.url));
const source = path.resolve(root, "../site");
const destination = path.join(root, "public");
const pages = [];
const NATIVE = new Set(["/equipe/", "/en/team/", "/partenaires/", "/en/partners/"]);
const languages = {};
async function visit(relative = "") {
  for (const entry of await readdir(path.join(source, relative), { withFileTypes: true })) {
    const name = path.posix.join(relative, entry.name);
    if (entry.isDirectory()) {
      if (name !== "assets") await visit(name);
    } else if (entry.name === "index.html" && !["index.html", "en/index.html"].includes(name)) {
      const route = `/${name.slice(0, -"index.html".length)}`;
      if (route.startsWith("/fr/")) continue;
      // pages site-v2 renders itself (src/app): their old copy would shadow nothing and fail check:site
      if (NATIVE.has(route)) continue;
      const target = path.join(destination, "legacy", name);
      await mkdir(path.dirname(target), { recursive: true });
      await cp(path.join(source, name), target);
      const html = await readFile(target, "utf8");
      const other = route.startsWith("/en/") ? "fr" : "en";
      const publicRoute = route.startsWith("/en/") ? route : `/fr${route}`;
      const alternate = html.match(new RegExp(`<link rel="alternate" hreflang="${other}" href="https://www\\.rayelinux\\.com([^\"]+)"`));
      if (alternate) {
        const altPath = other === "fr" && !alternate[1].startsWith("/fr/") ? `/fr${alternate[1]}` : alternate[1];
        languages[publicRoute] = altPath;
      }
      pages.push({ source: publicRoute, destination: `/legacy/${name}` });
    }
  }
}
function addHomes(xml, codes) {
  const origin = "https://www.rayelinux.com";
  const homes = [`${origin}/`, `${origin}/en/`];
  const links = codes.map((code) => `<xhtml:link rel="alternate" hreflang="${code}" href="${origin}/${code}/"/>\n`).join("");
  const blocks = xml.match(/<url>[\s\S]*?<\/url>\n/g) ?? [];
  let model;
  for (const block of blocks) {
    if (!homes.some((home) => block.includes(`<loc>${home}</loc>`))) continue;
    const withAll = block.replace(/(?=<xhtml:link rel="alternate" hreflang="x-default")/, links);
    xml = xml.replace(block, withAll);
    if (block.includes(`<loc>${origin}/</loc>`)) model = withAll;
  }
  if (!model) throw new Error("No home page in the sitemap");
  const added = codes.map((code) => model.replace(`<loc>${origin}/</loc>`, `<loc>${origin}/${code}/</loc>`)).join("");
  return xml.replace("</urlset>", `${added}</urlset>`);
}
await mkdir(destination, { recursive: true });
await cp(path.join(source, "assets"), path.join(destination, "assets"), { recursive: true });
await visit();
for (const name of ["sitemap.xml", "robots.txt", "stats.json", "761e54fd28c384f5fe38aec2ab1de2b7.txt"]) {
  await cp(path.join(source, name), path.join(destination, name));
}
// Russian and Ukrainian have a home page only, rendered here and unknown to ../site.
const sitemapFile = path.join(destination, "sitemap.xml");
await writeFile(sitemapFile, addHomes(await readFile(sitemapFile, "utf8"), ["ru", "uk"]));
await mkdir(path.join(root, "src/content"), { recursive: true });
await writeFile(path.join(root, "src/content/legacy-routes.json"), JSON.stringify(pages.sort((a, b) => a.source.localeCompare(b.source)), null, 2) + "\n");
await writeFile(path.join(root, "src/content/legacy-languages.json"), JSON.stringify(languages, null, 2) + "\n");
// New hero captures (tools/take_shots.py) need no text edit: their version comes from the manifest.
const shots = JSON.parse(await readFile(path.resolve(root, "../shots/manifest.json"), "utf8"));
await writeFile(path.join(root, "src/content/hero-shot.json"), JSON.stringify({ fr: shots["desktop-fr"].version, en: shots["desktop-en"].version }, null, 2) + "\n");
console.log(`Preserved ${pages.length} secondary pages and their original assets.`);
