import assert from "node:assert/strict";
import test from "node:test";
import { VERIFY_LIMIT_MS, discordIdOf, verifiedForMs } from "../src/lib/team/verify.ts";

const now = Date.UTC(2026, 11, 30, 12);
const seconds = (ms) => Math.floor(ms / 1000);
const member = { id: "123456", roles: ["developers"], role_names: ["Raye Developer"] };

test("a fresh check verifies for the time that is left", () => {
  assert.equal(verifiedForMs(member, seconds(now - 60_000), now), VERIFY_LIMIT_MS - 60_000);
});

test("no answer, an old check or a check from the future is never verified", () => {
  assert.equal(verifiedForMs(member, undefined, now), 0);
  assert.equal(verifiedForMs(member, seconds(now - VERIFY_LIMIT_MS), now), 0);
  assert.equal(verifiedForMs(member, seconds(now - 3_600_000), now), 0);
  assert.equal(verifiedForMs(member, seconds(now + 3_600_000), now), 0);
});

test("a member without a Discord id or a Discord role name is not verified", () => {
  assert.equal(verifiedForMs({ ...member, id: undefined }, seconds(now), now), 0);
  assert.equal(verifiedForMs({ ...member, role_names: [] }, seconds(now), now), 0);
});

test("the Discord id comes from the data or from the picture address, never from the name", () => {
  assert.equal(discordIdOf({ id: "42", avatar: null }), "42");
  assert.equal(discordIdOf({ avatar: "/api/team/avatar/77.png" }), "77");
  assert.equal(discordIdOf({ avatar: null }), null);
  assert.equal(discordIdOf({ avatar: "https://example.com/api/team/avatar/77.png" }), null);
});
