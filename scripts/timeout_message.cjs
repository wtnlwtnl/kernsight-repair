// Optional verification of one public commit, given the plain message on stdin.
// Example: git show -s --format=%B SHA | node scripts/timeout_message.cjs SHA
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const { normalize, extract } = require("./timeout_terms.cjs");

function project(text) {
  const digest = crypto.createHash("sha256").update(normalize(text), "utf8").digest("hex");
  return {digest, ...extract(text)};
}

if (require.main === module) {
  const sha = process.argv[2];
  if (!/^[a-f0-9]{40}$/.test(sha || "")) throw Error("Provide a full commit hash");
  const src = path.join(__dirname, "../results/timeout-framing/indicators.json");
  const entry = JSON.parse(fs.readFileSync(src,"utf8")).find(item => item.sha === sha);
  if (!entry || entry.missing) throw Error("No archived projection");
  const data = project(fs.readFileSync(0, "utf8"));
  for (const [name, value] of Object.entries(data)) {
    if (JSON.stringify(value) !== JSON.stringify(entry[name])) {
      throw Error("Different " + name + " for this commit");
    }
  }
  console.log("Projection verified for", sha);
}
module.exports = { project };
