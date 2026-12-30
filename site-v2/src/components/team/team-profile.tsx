"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import Image from "next/image";
import { BadgeCheck, ExternalLink, X } from "lucide-react";
import { teamMessages } from "@/content/team";
import type { PageLocale } from "@/lib/locales";

export type Profile = {
  name: string;
  initials: string;
  picture: string | null;
  roles: string[];
  discordId: string | null;
  /** Time until which the member may be shown as verified; 0 for never. */
  verifiedUntil: number;
};

const OpenProfileContext = createContext<(profile: Profile, opener: HTMLElement) => void>(() => {});
export const useOpenProfile = () => useContext(OpenProfileContext);

const isProfileEntry = () => Boolean((window.history.state as { rayeProfile?: boolean } | null)?.rayeProfile);

export function TeamProfileProvider({ locale, children }: { locale: PageLocale; children: ReactNode }) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [pictureFailed, setPictureFailed] = useState(false);
  const [verified, setVerified] = useState(false);
  const reloadHandled = useRef(false);
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const openerRef = useRef<HTMLElement | null>(null);
  const pressedOutside = useRef(false);
  const text = teamMessages[locale].profile;

  const open = useCallback((next: Profile, opener: HTMLElement) => {
    openerRef.current = opener;
    setPictureFailed(false);
    setVerified(Date.now() < next.verifiedUntil);
    setProfile(next);
  }, []);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!profile || !dialog || dialog.open) return;
    // one history entry, so that the back button of a phone closes the profile
    if (!isProfileEntry()) window.history.pushState({ rayeProfile: true }, "");
    dialog.showModal();
  }, [profile]);

  // the badge goes away at its time limit, also while the profile stays open
  useEffect(() => {
    if (!profile || !verified) return;
    const check = () => setVerified(Date.now() < profile.verifiedUntil);
    const timer = window.setTimeout(check, Math.max(0, profile.verifiedUntil - Date.now()));
    document.addEventListener("visibilitychange", check);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", check);
    };
  }, [profile, verified]);

  // a reload keeps the profile's history entry but not the dialog: step off that entry
  useEffect(() => {
    if (reloadHandled.current) return;
    reloadHandled.current = true;
    if (isProfileEntry() && !dialogRef.current?.open) window.history.back();
  }, []);

  useEffect(() => {
    const onPop = () => {
      if (!isProfileEntry()) dialogRef.current?.close();
    };
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  const close = () => dialogRef.current?.close();
  const onClose = () => {
    setProfile(null);
    openerRef.current?.focus({ preventScroll: true });
    if (isProfileEntry()) window.history.back();
  };

  return (
    <OpenProfileContext.Provider value={open}>
      {children}
      <dialog
        ref={dialogRef}
        className="team-profile"
        aria-labelledby="team-profile-name"
        onClose={onClose}
        onPointerDown={(event) => { pressedOutside.current = event.target === event.currentTarget; }}
        onClick={(event) => {
          if (pressedOutside.current && event.target === event.currentTarget) close();
        }}
      >
        {profile && (
          <div className="team-profile-body">
            <button type="button" className="team-profile-close" onClick={close} aria-label={text.close}>
              <X size={20} aria-hidden="true" />
            </button>
            {profile.picture && !pictureFailed ? (
              <Image className="team-profile-picture" src={profile.picture} width={96} height={96} alt="" unoptimized
                referrerPolicy="no-referrer" onError={() => setPictureFailed(true)} />
            ) : (
              <span className="team-profile-picture team-avatar-fallback" aria-hidden="true">{profile.initials}</span>
            )}
            <h2 id="team-profile-name">{profile.name}</h2>
            {verified && (
              <p className="team-profile-verified"><BadgeCheck size={18} aria-hidden="true" />{text.verified}</p>
            )}
            <h3>{text.roles}</h3>
            <ul role="list">{profile.roles.map((role) => <li key={role}>{role}</li>)}</ul>
            {profile.discordId && (
              <a className="team-profile-discord" href={`https://discord.com/users/${profile.discordId}`}
                target="_blank" rel="noopener noreferrer">
                {text.discord}<ExternalLink size={16} aria-hidden="true" />
                <span className="sr-only"> {text.newTab}</span>
              </a>
            )}
          </div>
        )}
      </dialog>
    </OpenProfileContext.Provider>
  );
}
