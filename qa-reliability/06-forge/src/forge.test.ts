/**
 * FORGE generation assertions:  npx tsx src/forge.test.ts
 *
 * Proves the pipeline produces structurally correct artifacts, not just that
 * it runs. A thin assert harness keeps the prototype dependency-light.
 */

import { AppContext, DeterministicBrain } from "./forge";
import { ForgeOrchestrator } from "./agents";

let passed = 0;
let failed = 0;
function check(name: string, cond: boolean) {
  if (cond) { passed++; console.log(`  ✓ ${name}`); }
  else { failed++; console.log(`  ✗ ${name}`); }
}

const context: AppContext = {
  appName: "DeepBlue OS",
  routes: { billing: "/billing", signup: "/signup" },
  businessRules: ["card must be valid", "currency must be supported"],
  users: {},
};

async function main() {
  const forge = new ForgeOrchestrator(new DeterministicBrain());
  const { feature, steps } = await forge.run(
    "Billing charges the tenant for usage at the end of the cycle.",
    context,
  );

  console.log("FORGE generation tests\n");

  // Feature Agent
  check("feature declares a Feature:", feature.startsWith("Feature:"));
  check("feature has a happy-path scenario", feature.includes("— happy path"));
  check("feature has one scenario per business rule (2)",
    (feature.match(/rule \d+ enforced/g) || []).length === 2);
  check("feature routes to the matching page (billing)",
    feature.includes('"billing" page'));
  check("negative scenarios assert a validation error",
    feature.includes("I should see a validation error"));

  // Step Definition Agent
  check("steps import cucumber bindings",
    steps.includes("import { Given, When, Then } from '@cucumber/cucumber'"));
  check("quoted values become {string} params",
    steps.includes("{string}") && steps.includes("arg0: string"));
  check("each generated step is a pending stub",
    steps.includes("throw new Error('Pending:"));
  check("no duplicate step bindings",
    countBindings(steps) === uniqueBindings(steps));

  console.log(`\n  ${passed} passed, ${failed} failed`);
  process.exit(failed ? 1 : 0);
}

function countBindings(s: string): number {
  return (s.match(/^(Given|When|Then)\(/gm) || []).length;
}
function uniqueBindings(s: string): number {
  const sigs = (s.match(/^(Given|When|Then)\('([^']*)'/gm) || []);
  return new Set(sigs).size;
}

main();
