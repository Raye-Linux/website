import Image from "next/image";
import type { Locale } from "@/lib/locales";
import type { TeamMember } from "@/lib/team/schema";

function initials(name: string, locale: Locale): string {
  return name.trim().split(/\s+/).slice(0, 2).map((part) => Array.from(part)[0] ?? "")
    .join("").toLocaleUpperCase(locale);
}

export function TeamMemberRow({ member, locale }: {
  member: TeamMember;
  locale: Locale;
}) {
  return (
    <li className="team-member">
      {member.avatarUrl ? (
        <Image className="team-avatar" src={member.avatarUrl} width={56} height={56}
          alt="" unoptimized referrerPolicy="no-referrer" />
      ) : (
        <span className="team-avatar team-avatar-fallback" aria-hidden="true">
          {initials(member.name, locale)}
        </span>
      )}
      <div className="team-member-name">
        <h3>{member.name}</h3>
        <p>{member.role_names.join(" · ")}</p>
      </div>
    </li>
  );
}
