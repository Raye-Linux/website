import assert from "node:assert/strict";
import test from "node:test";
import { splitTeamGroups } from "../src/lib/team/split.ts";

const member = (name, role_names) => ({ name, avatarUrl: null, roles: [], role_names });

test("separates Raye Team from admins and leaves other groups alone", () => {
  const groups = [
    { key: "team", members: [member("a", ["Raye Team", "Admin"]), member("b", ["Admin"]), member("c", ["Raye Team"])] },
    { key: "moderators", members: [member("m", ["Moderator"])] },
  ];
  const split = splitTeamGroups(groups);
  assert.deepEqual(split.get("raye-team").map((m) => m.name), ["a", "c"]);
  assert.deepEqual(split.get("admins").map((m) => m.name), ["b"]);
  assert.equal(split.get("team"), undefined);
  assert.equal(split.get("moderators").length, 1);
});

test("returns empty sections when there is no team group", () => {
  const split = splitTeamGroups([]);
  assert.equal(split.get("raye-team").length, 0);
  assert.equal(split.get("admins").length, 0);
});
