import type { TeamGroup, TeamMember } from "./schema";

const RAYE_TEAM_ROLE = "Raye Team";

/** The sections of the page, from the highest role to the lowest. */
export const SECTION_ORDER = ["raye-team", "admins", "moderators", "developers", "translators", "contributors", "testers"] as const;

/** One account, however many sections the data lists it in. Discord names are unique, so the name serves without an id. */
const accountOf = (member: TeamMember) => member.discordId ?? member.avatarUrl ?? `name:${member.name}`;

export function splitTeamGroups(groups: TeamGroup[]): Map<string, TeamMember[]> {
  const byKey = new Map(groups.map((group) => [group.key, group.members]));
  const staff = byKey.get("team") ?? [];
  byKey.delete("team");
  byKey.set("raye-team", staff.filter((member) => member.role_names.includes(RAYE_TEAM_ROLE)));
  byKey.set("admins", staff.filter((member) => !member.role_names.includes(RAYE_TEAM_ROLE)));
  // every member appears once, in the highest section; the row still lists all their roles
  const seen = new Set<string>();
  for (const key of SECTION_ORDER) {
    byKey.set(key, (byKey.get(key) ?? []).filter((member) => {
      const account = accountOf(member);
      if (seen.has(account)) return false;
      seen.add(account);
      return true;
    }));
  }
  return byKey;
}
