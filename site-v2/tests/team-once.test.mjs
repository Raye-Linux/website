import assert from "node:assert/strict";
import test from "node:test";
import { SECTION_ORDER, splitTeamGroups } from "../src/lib/team/split.ts";

const member = (name, id, role_names = []) => ({ name, discordId: id, avatarUrl: null, roles: [], role_names });
const flat = (sections) => SECTION_ORDER.flatMap((key) => (sections.get(key) ?? []).map((m) => `${key}:${m.name}`));

test("sections keep their order from highest to lowest role", () => {
  assert.deepEqual(SECTION_ORDER, ["raye-team", "admins", "moderators", "developers", "translators", "contributors", "testers"]);
});

test("each member appears once, in the section of the highest role", () => {
  const all = member("all", "1", ["Raye Team", "Admin", "Moderator", "Beta Tester"]);
  const mod = member("mod", "2", ["Moderator", "Raye Developer"]);
  const dev = member("dev", "3", ["Raye Developer", "Beta Tester"]);
  const tester = member("tester", "4", ["Beta Tester"]);
  const sections = splitTeamGroups([
    { key: "testers", members: [all, dev, tester] },
    { key: "developers", members: [mod, dev] },
    { key: "moderators", members: [all, mod] },
    { key: "team", members: [all] },
  ]);
  assert.deepEqual(flat(sections), ["raye-team:all", "moderators:mod", "developers:dev", "testers:tester"]);
  assert.deepEqual(sections.get("raye-team")[0].role_names, all.role_names);
  assert.deepEqual(sections.get("admins"), []);
});

test("two accounts of one person stay two members; copies of one account do not", () => {
  const sections = splitTeamGroups([
    { key: "developers", members: [member("same", "10"), member("same", "11")] },
    { key: "testers", members: [{ ...member("same", "10") }, { ...member("same", "11") }] },
  ]);
  assert.equal(sections.get("developers").length, 2);
  assert.equal(sections.get("testers").length, 0);
});

test("members without a Discord id are told apart by name", () => {
  const sections = splitTeamGroups([
    { key: "developers", members: [member("a", null)] },
    { key: "testers", members: [member("a", null), member("b", null)] },
  ]);
  assert.deepEqual(flat(sections), ["developers:a", "testers:b"]);
});
