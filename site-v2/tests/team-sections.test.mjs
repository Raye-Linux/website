import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { SECTION_ORDER, splitTeamGroups } from "../src/lib/team/split.ts";

const member = (name, role_names) => ({ name, discordId: null, avatarUrl: null, roles: [], role_names });
const flat = (sections) => SECTION_ORDER.flatMap((key) => (sections.get(key) ?? []).map((m) => `${key}:${m.name}`));

test("Raye Team is the first section", () => {
  assert.deepEqual(SECTION_ORDER, ["raye-team", "admins", "moderators", "developers", "translators", "contributors", "testers"]);
});

test("a member is listed in every section of their roles, with all roles shown", () => {
  const all = member("all", ["Raye Team", "Admin", "Moderator", "Beta Tester"]);
  const admin = member("admin", ["Admin"]);
  const sections = splitTeamGroups([
    { key: "testers", members: [all] },
    { key: "moderators", members: [all] },
    { key: "team", members: [all, admin] },
  ]);
  assert.deepEqual(flat(sections), ["raye-team:all", "admins:admin", "moderators:all", "testers:all"]);
  for (const key of ["raye-team", "moderators", "testers"]) {
    assert.deepEqual(sections.get(key)[0].role_names, all.role_names);
  }
});

test("the team page sends the whole list in the page itself", () => {
  const page = readFileSync(new URL("../src/components/team/team-page.tsx", import.meta.url), "utf8");
  assert.doesNotMatch(page, /<Suspense/);
});
