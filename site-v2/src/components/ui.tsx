import type { AnchorHTMLAttributes, ReactNode } from "react";
import Image from "next/image";
import { locales, type Locale } from "@/lib/locales";

export function Brand({ locale, label }: { locale: Locale; label: string }) {
  return (
    <a className="brand" href={locales[locale].home} aria-label={label}>
      <Image src="/assets/raye-mark.svg" width={40} height={40} alt="" unoptimized />
      <span>raye<span className="brand-linux">linux</span></span>
    </a>
  );
}

export function DiscordIcon({ size = 18 }: { size?: number }) {
  return (
    <Image
      src="https://cdn.simpleicons.org/discord"
      width={size}
      height={size}
      alt=""
      aria-hidden="true"
      unoptimized
      className="discord-icon"
    />
  );
}

type ButtonLinkProps = AnchorHTMLAttributes<HTMLAnchorElement> & {
  variant?: "primary" | "secondary";
};

export function ButtonLink({
  children,
  className = "",
  variant = "primary",
  ...props
}: ButtonLinkProps) {
  return (
    <a className={`button button-${variant} ${className}`} {...props}>
      {children}
    </a>
  );
}

export function Eyebrow({ children }: { children: ReactNode }) {
  return <p className="eyebrow">{children}</p>;
}
