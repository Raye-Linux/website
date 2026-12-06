import "server-only";
import { connection } from "next/server";
import { publicTeamResponseSchema, type TeamDirectoryResult } from "./schema";

const MAX_RESPONSE_BYTES = 256 * 1024;

export async function getTeamDirectory(): Promise<TeamDirectoryResult> {
  await connection();
  const configuredEndpoint = process.env.TEAM_API_URL;
  if (configuredEndpoint === "") return { status: "not-configured" };
  const endpoint = configuredEndpoint?.trim() || "https://rayelinux.com/api/team/public";

  try {
    const url = new URL(endpoint);
    if (!["http:", "https:"].includes(url.protocol) || url.username || url.password) {
      return { status: "unavailable" };
    }
    const response = await fetch(url, {
      headers: { Accept: "application/json" },
      next: { revalidate: 300 },
      redirect: "error",
      signal: AbortSignal.timeout(5000),
    });
    if (!response.ok || !response.headers.get("content-type")?.toLowerCase().includes("application/json")) {
      await response.body?.cancel();
      return { status: "unavailable" };
    }
    const reader = response.body?.getReader();
    if (!reader) return { status: "unavailable" };
    const chunks: Uint8Array[] = [];
    let length = 0;
    try {
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        length += value.byteLength;
        if (length > MAX_RESPONSE_BYTES) {
          await reader.cancel();
          return { status: "unavailable" };
        }
        chunks.push(value);
      }
    } finally { reader.releaseLock(); }
    const parsed = publicTeamResponseSchema.safeParse(JSON.parse(Buffer.concat(chunks).toString("utf8")));
    if (!parsed.success) return { status: "unavailable" };
    const directoryUrl = new URL(url);
    const groups = parsed.data.groups.map((group) => ({
      key: group.key,
      members: group.members.map(({ avatar, ...member }) => ({
        ...member,
        avatarUrl: avatar === null ? null : resolveAvatar(avatar, directoryUrl.origin),
      })),
    }));
    if (!groups.some((group) => group.members.length > 0)) return { status: "empty" };
    return { status: "ready", directory: { groups } };
  } catch {
    return { status: "unavailable" };
  }
}

function resolveAvatar(path: string, origin: string): string {
  const resolved = new URL(path, origin);
  if (resolved.protocol !== "https:" || resolved.origin !== origin) {
    throw new Error("Invalid public avatar URL");
  }
  return resolved.toString();
}
