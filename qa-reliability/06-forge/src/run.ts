/**
 * Runnable demo:  npx tsx src/run.ts
 *
 * Feeds a realistic multi-tenant onboarding requirement through the two-agent
 * pipeline and writes the generated artifacts to ./output, then prints them.
 *
 * Uses the DeterministicBrain so it runs with zero API keys and stable output.
 * Swap `new ClaudeBrain(process.env.ANTHROPIC_API_KEY!)` to use the real model.
 */

import { writeFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";
import { AppContext, DeterministicBrain } from "./forge";
import { ForgeOrchestrator } from "./agents";

const context: AppContext = {
  appName: "DeepBlue OS",
  routes: {
    signup: "/signup",
    billing: "/billing",
    inbox: "/inbox",
    workflows: "/workflows",
  },
  businessRules: [
    "email must be unique per tenant",
    "a tenant cannot provision before payment details are captured",
  ],
  users: {
    admin: { username: "admin@acme.test", role: "tenant_admin" },
  },
};

const requirement =
  "Tenant signup provisions a new workspace once payment details are captured.";

async function main() {
  const brain = new DeterministicBrain();
  const forge = new ForgeOrchestrator(brain);

  const { feature, steps } = await forge.run(requirement, context);

  const outDir = join(import.meta.dirname, "..", "output");
  mkdirSync(outDir, { recursive: true });
  writeFileSync(join(outDir, "tenant_signup.feature"), feature);
  writeFileSync(join(outDir, "tenant_signup.steps.ts"), steps);

  console.log("=== FORGE :: requirement ===\n");
  console.log("  " + requirement + "\n");
  console.log("=== Agent 1 (Feature Agent) → tenant_signup.feature ===\n");
  console.log(feature);
  console.log("=== Agent 2 (Step Definition Agent) → tenant_signup.steps.ts ===\n");
  console.log(steps);
  console.log("\nArtifacts written to skills/06-forge/output/");
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
