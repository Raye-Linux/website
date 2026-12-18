"use client";

import { useEffect } from "react";

const HEADER_FADE_DISTANCE = 96;

export function HomeHeaderScroll() {
  useEffect(() => {
    const header = document.querySelector<HTMLElement>(".site-header");
    if (!header) return;

    let previousProgress = -1;
    const updateHeader = () => {
      const progress = Math.min(1, Math.max(0, window.scrollY / HEADER_FADE_DISTANCE));
      if (progress === previousProgress) return;

      header.style.setProperty("--home-header-progress", String(progress));
      header.toggleAttribute("data-home-scrolled", progress > 0);
      previousProgress = progress;
    };

    updateHeader();
    window.addEventListener("scroll", updateHeader, { passive: true });
    return () => {
      window.removeEventListener("scroll", updateHeader);
      header.style.removeProperty("--home-header-progress");
      header.removeAttribute("data-home-scrolled");
    };
  }, []);

  return null;
}
