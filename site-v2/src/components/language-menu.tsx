"use client";

import { useEffect, useRef, type KeyboardEvent } from "react";
import { Check, Globe2 } from "lucide-react";
import { usePathname } from "next/navigation";
import legacyLanguages from "@/content/legacy-languages.json";
import { getDocTwinHref } from "@/lib/docs";
import { hasPages, locales, routes, type Locale } from "@/lib/locales";

/** The same page in the other language when it exists there, else that language's home page. */
function hrefIn(target: Locale, current: Locale, path: string) {
  if (target === current) return path;
  if (!hasPages(target) || !hasPages(current)) return locales[target].home;
  const route = Object.values(routes).find((entry) => entry[current] === path);
  return getDocTwinHref(current, path) ?? route?.[target] ?? (legacyLanguages as Record<string, string>)[path] ?? locales[target].home;
}

/** A disclosure with one link per language; <details> keeps it usable before the scripts load. */
export function LanguageMenu({ locale, label }: { locale: Locale; label: string }) {
  const pathname = usePathname();
  const path = pathname.endsWith("/") ? pathname : `${pathname}/`;
  const ref = useRef<HTMLDetailsElement>(null);

  const close = () => { if (ref.current) ref.current.open = false; };

  useEffect(() => {
    const onPointerDown = (event: PointerEvent) => {
      if (!ref.current?.contains(event.target as Node)) close();
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, []);

  const onKeyDown = (event: KeyboardEvent<HTMLDetailsElement>) => {
    const details = event.currentTarget;
    if (event.key === "Escape" && details.open) {
      details.open = false;
      details.querySelector("summary")?.focus();
      return;
    }
    if (!["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    details.open = true;
    const links = [...details.querySelectorAll("a")];
    const at = links.indexOf(document.activeElement as HTMLAnchorElement);
    const next = event.key === "Home" ? 0
      : event.key === "End" ? links.length - 1
      : event.key === "ArrowDown" ? (at + 1) % links.length
      : (at <= 0 ? links.length : at) - 1;
    links[next]?.focus();
  };

  const remember = (code: Locale) => {
    try { localStorage.setItem("raye-lang", code); } catch {}
  };

  return (
    <details
      className="language-menu"
      ref={ref}
      onKeyDown={onKeyDown}
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) close();
      }}
    >
      <summary className="language-link" aria-label={`${locale.toUpperCase()}, ${label} : ${locales[locale].name}`}>
        <Globe2 size={16} aria-hidden="true" />{locale.toUpperCase()}
      </summary>
      <ul>
        {(Object.keys(locales) as Locale[]).map((code) => (
          <li key={code}>
            <a
              href={hrefIn(code, locale, path)}
              hrefLang={code}
              lang={code}
              data-set-lang={code}
              aria-current={code === locale ? "true" : undefined}
              onClick={() => { remember(code); close(); }}
              onAuxClick={() => remember(code)}
            >
              {locales[code].name}
              {code === locale && <Check size={15} aria-hidden="true" />}
            </a>
          </li>
        ))}
      </ul>
    </details>
  );
}
