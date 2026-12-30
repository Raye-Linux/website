"use client";

import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import { ChevronRight } from "lucide-react";
import type { PageLocale } from "@/lib/locales";
import type { TeamMember } from "@/lib/team/schema";
import { releaseFallbackSlot, useTeamAvatar } from "./team-avatars-context";
import { useOpenProfile } from "./team-profile";

function initials(name: string, locale: PageLocale): string {
  return name.trim().split(/\s+/).slice(0, 2).map((part) => Array.from(part)[0] ?? "")
    .join("").toLocaleUpperCase(locale);
}

export function TeamMemberRow({ member, locale, category }: {
  member: TeamMember;
  locale: PageLocale;
  category: string;
}) {
  const openProfile = useOpenProfile();
  const loadedAt = useRef(0);
  useEffect(() => { loadedAt.current = Date.now(); }, [member]);
  const rowRef = useRef<HTMLLIElement | null>(null);
  const settledRef = useRef(false);
  const [visible, setVisible] = useState(false);
  const [failedSrc, setFailedSrc] = useState<string | null>(null);

  useEffect(() => {
    if (!member.avatarUrl || visible) return;
    const node = rowRef.current;
    if (!node || typeof IntersectionObserver === "undefined") {
      const timer = window.setTimeout(() => setVisible(true), 0);
      return () => window.clearTimeout(timer);
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { rootMargin: "200px" },
    );
    observer.observe(node);
    return () => observer.disconnect();
  }, [member.avatarUrl, visible]);

  const { src, isFallback } = useTeamAvatar(member.avatarUrl, visible);
  const showImage = Boolean(src) && failedSrc !== src;

  const finishFallback = () => {
    if (isFallback && !settledRef.current) {
      settledRef.current = true;
      releaseFallbackSlot();
    }
  };

  useEffect(() => {
    return () => {
      if (isFallback && !settledRef.current) {
        settledRef.current = true;
        releaseFallbackSlot();
      }
    };
  }, [isFallback]);

  return (
    <li className="team-member" ref={rowRef}>
      {showImage && src ? (
        <Image
          className="team-avatar"
          src={src}
          width={56}
          height={56}
          alt=""
          unoptimized
          referrerPolicy="no-referrer"
          onLoad={finishFallback}
          onError={() => {
            finishFallback();
            setFailedSrc(src);
          }}
        />
      ) : (
        <span className="team-avatar team-avatar-fallback" aria-hidden="true">
          {initials(member.name, locale)}
        </span>
      )}
      <div className="team-member-name">
        <h3>
          <button type="button" className="team-member-open" aria-haspopup="dialog"
            onClick={(event) => openProfile({
              name: member.name,
              initials: initials(member.name, locale),
              picture: showImage ? src : null,
              roles: member.role_names.length ? member.role_names : [category],
              discordId: member.discordId,
              // a page left open does not keep an old check
              verifiedUntil: loadedAt.current && member.verifiedForMs ? loadedAt.current + member.verifiedForMs : 0,
            }, event.currentTarget)}>
            {member.name}
          </button>
        </h3>
        <p>{member.role_names.join(" · ")}</p>
      </div>
      <ChevronRight className="team-member-more" size={18} aria-hidden="true" />
    </li>
  );
}
