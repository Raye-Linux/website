import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";

const origin = process.env.SITE_URL || "http://127.0.0.1:3000";
const routes = JSON.parse(await readFile(new URL("../src/content/legacy-routes.json", import.meta.url), "utf8"));
const targets = new Set(["/robots.txt", "/sitemap.xml", "/assets/favicon.svg"]);

// Root "/" serves English by default and loads lang.js to redirect every browser to /<lang>/
{
  const response = await fetch(new URL("/", origin), { redirect: "manual" });
  assert.equal(response.status, 200, "/");
  const html = await response.text();
  assert.match(html, /<html[^>]*lang="en"/, "/ should be English by default");
  const renderedHeading = html.match(/<h1[^>]*>([\s\S]*?)<\/h1>/)?.[1].replace(/<[^>]*>/g, "").trim();
  assert.equal(renderedHeading, "Keep your Windows habits, on Linux", "/ heading");
  assert.ok(html.includes("/assets/lang.js"), "/ loads lang.js");
  assert.ok(html.includes('rel="canonical" href="https://www.rayelinux.com/en/"'), "/ canonical");
  for (const code of ["fr", "en", "ru", "uk", "x-default"]) assert.ok(html.includes(`hrefLang="${code}"`), `/ ${code}`);
  assert.ok(html.includes("desktop-en-1600.webp"), "/ English hero screenshot");
  console.log("PASS /: English default homepage, metadata, hreflang and lang.js redirect script");
}

for (const [path, lang, heading] of [["/fr/", "fr", "Gardez vos habitudes Windows, sous Linux"], ["/en/", "en", "Keep your Windows habits, on Linux"]]) {
  const response = await fetch(new URL(path, origin), { redirect: "manual" });
  assert.equal(response.status, 200, path);
  const html = await response.text();
  assert.match(html, new RegExp(`<html[^>]*lang="${lang}"`));
  assert.ok(!html.includes("/assets/lang.js"), `${path} must not load root redirect script`);
  assert.equal((html.match(/<h1[ >]/g) || []).length, 1, "One primary heading");
  const renderedHeading = html.match(/<h1[^>]*>([\s\S]*?)<\/h1>/)?.[1].replace(/<[^>]*>/g, "").trim();
  assert.equal(renderedHeading, heading);
  assert.ok(html.includes(`https://www.rayelinux.com${path}`));
  assert.ok(html.includes('hrefLang="fr"') && html.includes('hrefLang="en"'));
  assert.ok(html.includes(`desktop-${lang}-1600.webp`), `Real desktop screenshot in the hero: ${path}`);
  assert.ok(html.includes('id="fit"'), `Honest "Is Raye for you?" section: ${path}`);
  assert.ok(html.includes(`id="${lang === "fr" ? "avis" : "reviews"}"`), `Reviews section on the home page: ${path}`);
  const [download, donate, label] = lang === "fr"
    ? ["/fr/telecharger/", "/fr/don/", "Faire un don"]
    : ["/en/download/", "/en/donate/", "Donate"];
  const header = html.match(/<header\b[^>]*>([\s\S]*?)<\/header>/)?.[1] ?? "";
  const menus = [...header.matchAll(/<nav\b[^>]*>([\s\S]*?)<\/nav>/g)];
  assert.equal(menus.length, 2, "Desktop and mobile navigation");
  for (const [, menu] of menus) {
    const links = [...menu.matchAll(/<a\b[^>]*href="([^"]+)"[^>]*>(.*?)<\/a>/gs)];
    const index = links.findIndex(([, href]) => href === download);
    assert.ok(index >= 0, "Download in header");
    assert.deepEqual(links[index + 1]?.slice(1), [donate, label], "Donate after Download");
  }
  assert.ok(html.includes('href="#main"'));
  assert.ok(html.includes('href="https://discord.gg/rayelinux"'), `Discord link: ${path}`);
  assert.ok(html.includes('class="discord-card"'), `Discord card on the home page: ${path}`);
  assert.ok(!response.headers.get("content-security-policy").includes("hcb.hackclub.com"), path);
  assert.equal(response.headers.get("x-content-type-options"), "nosniff");
  assert.notEqual(response.headers.get("x-robots-tag"), "noindex");
  for (const match of html.matchAll(/(?:href|src)="(\/[^"#]*)"/g)) {
    targets.add(match[1].replaceAll("&amp;", "&"));
  }
  console.log(`PASS ${path}: language, metadata, navigation, desktop screenshot, fit and reviews sections and main heading`);
}

const localHomes = new Set();
for (const [path, lang, heading, note] of [
  ["/ru/", "ru", "Привычки из Windows остаются с вами в Linux", "(на английском)"],
  ["/uk/", "uk", "Ваші звички з Windows залишаються з вами в Linux", "(англійською)"],
]) {
  const response = await fetch(new URL(path, origin), { redirect: "manual" });
  assert.equal(response.status, 200, path);
  const html = await response.text();
  assert.ok(html.includes(`<html lang="${lang}"`), path);
  assert.equal(html.match(/<h1[^>]*>([\s\S]*?)<\/h1>/)?.[1].replace(/<[^>]*>/g, "").trim(), heading, path);
  assert.ok(html.includes(`rel="canonical" href="https://www.rayelinux.com${path}"`), path);
  for (const code of ["fr", "en", "ru", "uk", "x-default"]) assert.ok(html.includes(`hrefLang="${code}"`), `${path} ${code}`);
  assert.ok(html.includes('class="language-menu"') && html.includes('id="reviews"') && html.includes(note), path);
  for (const [, href] of html.matchAll(/(?:href|src)="(\/[^"#]*)(?:#[^"]*)?"/g)) {
    assert.ok(!/^\/(ru|uk)\/./.test(href), `${path} links a page that does not exist: ${href}`);
    localHomes.add(href.replaceAll("&amp;", "&"));
  }
  console.log(`PASS ${path}: language, metadata, language menu and no page missing in this language`);
}
for (const target of localHomes) {
  if (target.startsWith("/api/")) continue;
  const response = await fetch(new URL(target, origin));
  assert.equal(response.status, 200, target);
  await response.arrayBuffer();
}
console.log(`PASS ${localHomes.size} links and assets of the Russian and Ukrainian pages`);

for (const [path, lang, twin, label] of [
  ["/fr/don/", "fr", "/en/donate/", "Faire un don"],
  ["/en/donate/", "en", "/fr/don/", "Donate"],
]) {
  const response = await fetch(new URL(path, origin), { redirect: "manual" });
  assert.equal(response.status, 200, path);
  const html = await response.text();
  assert.ok(html.includes(`<html lang="${lang}"`), path);
  assert.ok(html.includes(`href="${twin}" hrefLang="${lang === "fr" ? "en" : "fr"}"`), path);
  const footer = html.match(/<footer\b[^>]*>([\s\S]*?)<\/footer>/)?.[1];
  assert.ok(footer?.includes(`<a href="${path}">${label}</a>`), path);
  const main = html.match(/<main\b[^>]*>([\s\S]*?)<\/main>/)?.[1];
  const form = "https://hcb.hackclub.com/donations/start/raye-linux";
  const frame = main?.match(/<iframe\b[^>]*>/)?.[0];
  assert.ok(frame?.includes(`src="${form}"`) && frame.includes('scrolling="yes"'), path);
  assert.ok(main.includes(`href="${form}"`), path);
  assert.ok(main.includes('href="https://hcb.hackclub.com/raye-linux"'), path);
  assert.match(main, /<img\b[^>]*src="https:\/\/graph\.hcb\.hackclub\.com\/raye-linux"/, path);
  const policy = response.headers.get("content-security-policy").split(/;\s*/);
  assert.equal(policy.find((p) => p.startsWith("frame-src ")), "frame-src https://hcb.hackclub.com");
  assert.equal(policy.find((p) => p.startsWith("img-src ")), "img-src 'self' https://rayelinux.com blob: data: https://graph.hcb.hackclub.com");
  console.log(`PASS ${path}: HCB form, fallback, graph, ledger, CSP, language switch and footer`);
}

for (const [path, lang, twin, download, heading] of [
  ["/fr/merci/", "fr", "/en/thank-you/", "/fr/telecharger/", "Merci pour votre don"],
  ["/en/thank-you/", "en", "/fr/merci/", "/en/download/", "Thank you for your donation"],
]) {
  const response = await fetch(new URL(path, origin), { redirect: "manual" });
  assert.equal(response.status, 200, path);
  const html = await response.text();
  assert.ok(html.includes(`<html lang="${lang}"`), path);
  assert.match(html, /<meta name="robots" content="noindex\b/, path);
  assert.ok(html.includes(`href="${twin}" hrefLang="${lang === "fr" ? "en" : "fr"}"`), path);
  const main = html.match(/<main\b[^>]*>([\s\S]*?)<\/main>/)?.[1];
  assert.ok(main?.includes(`<h1>${heading}`), path);
  for (const href of [download, "https://discord.gg/rayelinux", "https://hcb.hackclub.com/raye-linux"]) {
    assert.ok(main.includes(`href="${href}"`), `${path} links to ${href}`);
  }
  console.log(`PASS ${path}: donor thanks, noindex, language switch and links`);
}

for (const docPath of ["/fr/docs/", "/en/docs/", "/fr/docs/installer/", "/en/docs/installing/", "/en/docs/gaming/", "/fr/docs/jeux/", "/en/docs/for-developers/"]) {
  const response = await fetch(new URL(docPath, origin));
  assert.equal(response.status, 200, docPath);
  const html = await response.text();
  assert.ok(html.includes('class="docs-sidebar"'), `Docs sidebar: ${docPath}`);
  assert.ok(html.includes('class="docs-toc"'), `Docs On this page ToC: ${docPath}`);
  assert.ok(html.includes('class="docs-edit-link"'), `Docs Edit on GitHub link: ${docPath}`);
  assert.ok(html.includes('class="docs-pager"'), `Docs Prev/Next pagination: ${docPath}`);
}
console.log("PASS bilingual documentation hub: sidebar, ToC, edit link, prev/next pager");

for (const route of routes) {
  const response = await fetch(new URL(route.source, origin), { redirect: "manual" });
  assert.equal(response.status, 200, route.source);
  assert.notEqual(response.headers.get("x-robots-tag"), "noindex", route.source);
  const expected = await readFile(new URL(`../public${route.destination}`, import.meta.url), "utf8");
  const html = await response.text();
  const content = expected.match(/<main\b[^>]*>([\s\S]*?)<\/main>/)?.[1];
  const expectedTitle = expected.match(/<h1[^>]*>([\s\S]*?)<\/h1>/)?.[1];
  assert.ok(content && expectedTitle && html.includes(expectedTitle), `Unchanged article heading and forms: ${route.source}`);
  assert.equal((html.match(/class="site-header"/g) || []).length, 1, route.source);
  assert.equal((html.match(/class="site-footer"/g) || []).length, 1, route.source);
  assert.ok(!html.includes('class="topbar"'), `Replaced old navigation: ${route.source}`);
}
console.log(`PASS ${routes.length} preserved pages: HTTP 200, original content and shared navigation/footer`);

for (const target of targets) {
  // /api/ is the backend (sign-in, reviews), behind nginx in production, not this server
  if (target.startsWith("/api/")) continue;
  const response = await fetch(new URL(target, origin));
  assert.equal(response.status, 200, target);
  await response.arrayBuffer();
}
console.log(`PASS ${targets.size} homepage links and assets`);

for (const [from, to] of [
  ["/bureau/", "/fr/bureau/"],
  ["/installer/?from=test", "/fr/installer/?from=test"],
  ["/docs/", "/fr/docs/"],
  ["/docs/installer/", "/fr/docs/installer/"],
  ["/don/", "/fr/don/"],
  ["/equipe/", "/fr/equipe/"],
  ["/merci/", "/fr/merci/"],
  ["/partenaires/", "/fr/partenaires/"],
  ["/download/", "/en/download/"],
  ["/roadmap/", "/en/whats-new/"],
  ["/en/index.html", "/en/"],
  ["/fr/index.html", "/fr/"],
  ["/bureau/index.html", "/fr/bureau/"],
  ["/fr/bureau/index.html", "/fr/bureau/"],
  ["/avis/", "/fr/#avis"],
  ["/avis/index.html", "/fr/#avis"],
  ["/fr/avis/", "/fr/#avis"],
  ["/fr/reviews/", "/fr/#avis"],
  ["/rejoindre/beta-publique/", "/fr/insider/"],
  ["/fr/rejoindre/beta-publique/", "/fr/insider/"],
  ["/en/reviews/", "/en/#reviews"],
  ["/en/reviews/?a=1", "/en/?a=1#reviews"],
  ["/ru/reviews/", "/ru/#reviews"],
  ["/uk/reviews/", "/uk/#reviews"],
]) {
  const response = await fetch(new URL(from, origin), { redirect: "manual" });
  assert.equal(response.status, 308, from);
  assert.equal(new URL(response.headers.get("location"), origin).href, new URL(to, origin).href, from);
}
assert.equal((await fetch(new URL("/this-page-does-not-exist/", origin))).status, 404);
assert.equal((await fetch(new URL(routes[0].destination, origin))).headers.get("x-robots-tag"), "noindex");
console.log("PASS historical redirects (old reviews pages too), query preservation, 404 and snapshot indexing protection");
