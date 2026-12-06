"use client";

import Image from "next/image";
import { useRef, useState, type KeyboardEvent } from "react";
import { FolderOpen, Monitor, Settings2 } from "lucide-react";
import type { Messages } from "@/content/messages";
import type { Locale } from "@/lib/locales";

const shots = ["desktop", "explorer", "settings"] as const;
const icons = [Monitor, FolderOpen, Settings2];

type GalleryProps = { locale: Locale; text: Messages["gallery"] };

export function DesktopGallery({ locale, text }: GalleryProps) {
  const [selected, setSelected] = useState(0);
  const tabs = useRef<(HTMLButtonElement | null)[]>([]);

  function handleKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    let next = selected;
    if (event.key === "ArrowRight") next = (selected + 1) % shots.length;
    else if (event.key === "ArrowLeft") next = (selected + shots.length - 1) % shots.length;
    else if (event.key === "Home") next = 0;
    else if (event.key === "End") next = shots.length - 1;
    else return;

    event.preventDefault();
    setSelected(next);
    tabs.current[next]?.focus();
  }

  return (
    <div className="desktop-gallery">
      {shots.map((shot, index) => (
        <div
          key={shot}
          id={`shot-${shot}`}
          role="tabpanel"
          aria-labelledby={`tab-${shot}`}
          hidden={selected !== index}
          tabIndex={0}
          className="screenshot-frame"
        >
          <Image
            src={`/assets/shots/${shot}-${locale}-1600.webp`}
            alt={text.alts[index]}
            width={1600}
            height={1000}
            sizes="(min-width: 1600px) 1360px, (min-width: 1280px) 1200px, 92vw"
            preload={index === 0}
            className="desktop-image"
          />
        </div>
      ))}
      <div
        className="gallery-tabs"
        role="tablist"
        aria-label={text.label}
        onKeyDown={handleKeyDown}
      >
        {shots.map((shot, index) => {
          const Icon = icons[index];
          return (
            <button
              key={shot}
              id={`tab-${shot}`}
              ref={(element) => { tabs.current[index] = element; }}
              type="button"
              role="tab"
              aria-selected={selected === index}
              aria-controls={`shot-${shot}`}
              tabIndex={selected === index ? 0 : -1}
              onClick={() => setSelected(index)}
            >
              <Icon size={17} aria-hidden="true" />{text.tabs[index]}
            </button>
          );
        })}
      </div>
    </div>
  );
}
