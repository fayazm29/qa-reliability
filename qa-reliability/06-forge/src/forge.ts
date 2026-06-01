/**
 * FORGE — Feature-Oriented Requirements-to-Gherkin Engine
 * =======================================================
 *
 * A multi-agent test-generation pipeline. Plain-English requirements go in;
 * executable Playwright + Cucumber BDD artifacts come out. This prototype
 * implements the first two agents of the assembly line end-to-end:
 *
 *     Feature Agent        requirement (plain English) -> Gherkin .feature
 *     Step Definition Agent  Gherkin -> Playwright step definition stubs
 *
 * The remaining agents (POM, Locator/Inspector via Playwright MCP, Code Review,
 * Script Healer, Execution, Report) are designed but NOT built — this is a
 * deliberately scoped, honest prototype, not the full pipeline.
 *
 * Each agent is a pure function of (context, input) -> output, so the orchestrator
 * can chain them and a real LLM can be swapped in behind the `Brain` interface
 * without touching agent logic.
 *
 * Credit: the assembly-line framing is inspired by Gaurav Sharma's public TAAL
 * concept. FORGE is an independent implementation of that idea on a
 * Python-free TypeScript/Playwright/Cucumber stack, with its own naming.
 */

// ---------------------------------------------------------------------------
// Context Layer — what makes the pipeline reusable across apps (TAAL's idea)
// ---------------------------------------------------------------------------

export interface AppContext {
  appName: string;
  /** Known routes/pages the tests will navigate. */
  routes: Record<string, string>;
  /** Business rules the Feature Agent should encode as scenarios. */
  businessRules: string[];
  /** Reusable test users by role. */
  users: Record<string, { username: string; role: string }>;
}

// ---------------------------------------------------------------------------
// The Brain seam — deterministic for tests, real Claude in production
// ---------------------------------------------------------------------------

export interface Brain {
  /** Given a system prompt + user input, return text. */
  complete(systemPrompt: string, userInput: string): Promise<string>;
}

/**
 * Deterministic stand-in so the prototype runs with zero API keys and the
 * output is byte-stable for assertions. It does real structural work — it is
 * not a hardcoded string — turning a requirement into Gherkin via simple rules.
 */
export class DeterministicBrain implements Brain {
  async complete(systemPrompt: string, userInput: string): Promise<string> {
    if (systemPrompt.includes("FEATURE_AGENT")) {
      return synthesiseFeature(userInput);
    }
    if (systemPrompt.includes("STEP_AGENT")) {
      return synthesiseSteps(userInput);
    }
    throw new Error("DeterministicBrain: unknown agent prompt");
  }
}

/**
 * Production seam. Not exercised in the demo (no key), but shows exactly where
 * the real model plugs in — same interface, so agents never change.
 *
 * Per the toolkit conventions: server-side key, JSON/text discipline.
 */
export class ClaudeBrain implements Brain {
  constructor(private apiKey: string, private model = "claude-sonnet-4-5") {}

  async complete(systemPrompt: string, userInput: string): Promise<string> {
    const res = await fetch("https://api.anthropic.com/v1/messages", {
      method: "POST",
      headers: {
        "content-type": "application/json",
        "x-api-key": this.apiKey,
        "anthropic-version": "2023-06-01",
      },
      body: JSON.stringify({
        model: this.model,
        max_tokens: 1500,
        system: systemPrompt,
        messages: [{ role: "user", content: userInput }],
      }),
    });
    const data = await res.json();
    return (data.content ?? [])
      .filter((b: any) => b.type === "text")
      .map((b: any) => b.text)
      .join("\n");
  }
}

// ---------------------------------------------------------------------------
// The deterministic synthesis the fake Brain performs
// ---------------------------------------------------------------------------

function synthesiseFeature(input: string): string {
  const payload = JSON.parse(input) as { requirement: string; context: AppContext };
  const { requirement, context } = payload;

  const title = requirement.replace(/\.$/, "");
  const lines: string[] = [];
  lines.push(`Feature: ${title}`);
  lines.push(`  As a user of ${context.appName}`);
  lines.push(`  I want to ${lowerFirst(title)}`);
  lines.push(`  So that the business outcome is achieved`);
  lines.push("");

  // Happy path
  lines.push(`  Scenario: ${title} — happy path`);
  lines.push(`    Given I am on the "${pickRoute(context, requirement)}" page`);
  lines.push(`    When I complete the "${lowerFirst(title)}" flow with valid input`);
  lines.push(`    Then I should see a success confirmation`);
  lines.push("");

  // One negative scenario per business rule (the part teams skip)
  context.businessRules.forEach((rule, i) => {
    lines.push(`  Scenario: ${title} — rule ${i + 1} enforced`);
    lines.push(`    Given I am on the "${pickRoute(context, requirement)}" page`);
    lines.push(`    When I attempt the flow violating: ${rule}`);
    lines.push(`    Then I should see a validation error`);
    lines.push(`    And the action should not complete`);
    lines.push("");
  });

  return lines.join("\n").trimEnd() + "\n";
}

function synthesiseSteps(input: string): string {
  const feature = input;
  // Extract unique Given/When/Then/And step texts from the feature.
  const stepLines = feature
    .split("\n")
    .map((l) => l.trim())
    .filter((l) => /^(Given|When|Then|And) /.test(l));

  const seen = new Set<string>();
  const steps: { keyword: string; text: string }[] = [];
  for (const line of stepLines) {
    const m = line.match(/^(Given|When|Then|And)\s+(.*)$/);
    if (!m) continue;
    const text = m[2];
    if (seen.has(text)) continue;
    seen.add(text);
    steps.push({ keyword: m[1] === "And" ? "Then" : m[1], text });
  }

  const out: string[] = [];
  out.push(`import { Given, When, Then } from '@cucumber/cucumber';`);
  out.push(`import { expect } from '@playwright/test';`);
  out.push(`import { CustomWorld } from '../support/world';`);
  out.push("");
  for (const s of steps) {
    const { pattern, params } = toCucumberPattern(s.text);
    const fn = s.keyword as "Given" | "When" | "Then";
    out.push(`${fn}('${pattern}', async function (this: CustomWorld${params}) {`);
    out.push(`  // TODO: implement — generated stub from FORGE`);
    out.push(`  throw new Error('Pending: ${escapeComment(s.text)}');`);
    out.push(`});`);
    out.push("");
  }
  return out.join("\n");
}

// ---------------------------------------------------------------------------
// helpers
// ---------------------------------------------------------------------------

function lowerFirst(s: string): string {
  return s.charAt(0).toLowerCase() + s.slice(1);
}

function pickRoute(ctx: AppContext, requirement: string): string {
  const keys = Object.keys(ctx.routes);
  const hit = keys.find((k) => requirement.toLowerCase().includes(k.toLowerCase()));
  return hit ?? keys[0] ?? "home";
}

/** Turn a free-text step into a Cucumber expression, quoting "..." as {string}. */
function toCucumberPattern(text: string): { pattern: string; params: string } {
  let idx = 0;
  const params: string[] = [];
  const pattern = text.replace(/"[^"]*"/g, () => {
    params.push(`arg${idx}: string`);
    idx += 1;
    return "{string}";
  });
  const paramStr = params.length ? `, ${params.join(", ")}` : "";
  return { pattern, params: paramStr };
}

function escapeComment(s: string): string {
  return s.replace(/'/g, "\\'");
}
