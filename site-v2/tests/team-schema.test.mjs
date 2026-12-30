import assert from "node:assert/strict";
import test from "node:test";
import { publicTeamResponseSchema } from "../src/lib/team/schema.ts";

const publishedShape = () => ({
  groups: [{
    key: "developers",
    members: [{
      name: "hesaboat",
      avatar: "/api/team/avatar/554847371561926667.png",
      roles: ["developers", "translators"],
      role_names: ["Raye Developer", "Translator"],
    }],
  }],
});

test("accepts the public API payload and null avatars", () => {
  assert.equal(publicTeamResponseSchema.safeParse(publishedShape()).success, true);
  const payload = publishedShape();
  payload.groups[0].members[0].avatar = null;
  assert.equal(publicTeamResponseSchema.safeParse(payload).success, true);
  assert.equal(publicTeamResponseSchema.safeParse({ groups: [] }).success, true);
});

test("rejects malformed required fields and excessive collections", () => {
  const payload = publishedShape();
  payload.groups[0].members[0].roles = [];
  assert.equal(publicTeamResponseSchema.safeParse(payload).success, true);
  assert.equal(publicTeamResponseSchema.safeParse({ groups: [{ key: "developers", members: [{}] }] }).success, false);
  assert.equal(publicTeamResponseSchema.safeParse({ groups: Array.from({ length: 51 }, (_, i) => ({ key: String(i), members: [] })) }).success, false);
});

test("accepts the member id and the check time, and drops an id that is not a number", () => {
  const payload = publishedShape();
  payload.checked_at = 1798649672;
  payload.groups[0].members[0].id = "123";
  const parsed = publicTeamResponseSchema.parse(payload);
  assert.equal(parsed.checked_at, 1798649672);
  assert.equal(parsed.groups[0].members[0].id, "123");
  payload.groups[0].members[0].id = "../me";
  payload.checked_at = "now";
  const bad = publicTeamResponseSchema.parse(payload);
  assert.equal(bad.groups[0].members[0].id, undefined);
  assert.equal(bad.checked_at, undefined);
});

test("ignores additional fields to tolerate compatible upstream additions", () => {
  const payload = publishedShape();
  payload.generated_at = "2026-12-06T00:00:00Z";
  payload.groups[0].members[0].discord_id = "private-to-the-contract";
  const parsed = publicTeamResponseSchema.safeParse(payload);
  assert.equal(parsed.success, true);
  assert.equal("discord_id" in parsed.data.groups[0].members[0], false);
});
