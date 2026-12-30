/** The Discord member list is read every 3 minutes. Older than this, nobody is shown as verified. */
export const VERIFY_LIMIT_MS = 15 * 60 * 1000;
const CLOCK_SKEW_MS = 2 * 60 * 1000;
const AVATAR_ID = /^\/api\/team\/avatar\/([0-9]{1,20})\.png$/;

export function discordIdOf(member: { id?: string; avatar: string | null }): string | null {
  return member.id ?? member.avatar?.match(AVATAR_ID)?.[1] ?? null;
}

/** How long this member may still be shown as verified; 0 means not verified. */
export function verifiedForMs(
  member: { id?: string; role_names: string[] }, checkedAt: number | undefined, now = Date.now(),
): number {
  if (!member.id || !member.role_names.length || checkedAt === undefined) return 0;
  const age = now - checkedAt * 1000;
  if (age < -CLOCK_SKEW_MS || age >= VERIFY_LIMIT_MS) return 0;
  return VERIFY_LIMIT_MS - Math.max(0, age);
}
