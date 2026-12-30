import type { TeamGroup, TeamMember } from "./schema";

const RAYE_TEAM_ROLE = "Raye Team";

/** The sections of the page, from the highest role to the lowest. */
export const SECTION_ORDER = ["raye-team", "admins", "moderators", "developers", "translators", "contributors", "testers"] as const;

export function splitTeamGroups(groups: TeamGroup[]): Map<string, TeamMember[]> {
  const byKey = new Map(groups.map((group) => [group.key, group.members]));
  const staff = byKey.get("team") ?? [];
  byKey.delete("team");
  byKey.set("raye-team", staff.filter((member) => member.role_names.includes(RAYE_TEAM_ROLE)));
  byKey.set("admins", staff.filter((member) => !member.role_names.includes(RAYE_TEAM_ROLE)));
  return byKey;
}
