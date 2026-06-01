/**
 * The agents and the orchestrator that chains them.
 *
 * Each agent is a thin wrapper around the Brain with its own system prompt.
 * The orchestrator passes the Feature Agent's output as the Step Agent's input —
 * the "assembly line" handoff, in miniature.
 */

import { AppContext, Brain } from "./forge";

const FEATURE_SYSTEM = `FEATURE_AGENT
You convert a plain-English requirement into a Gherkin .feature file.
Always produce one happy-path scenario and one negative scenario per business rule.
Output Gherkin only — no prose, no fences.`;

const STEP_SYSTEM = `STEP_AGENT
You convert a Gherkin .feature file into Playwright + Cucumber step definition stubs in TypeScript.
Each unique step becomes one binding. Quoted values become {string} parameters.
Output TypeScript only — no prose, no fences.`;

export interface ForgeResult {
  feature: string; // .feature file contents
  steps: string;   // .steps.ts file contents
}

export class FeatureAgent {
  constructor(private brain: Brain) {}
  async run(requirement: string, context: AppContext): Promise<string> {
    return this.brain.complete(
      FEATURE_SYSTEM,
      JSON.stringify({ requirement, context }),
    );
  }
}

export class StepDefinitionAgent {
  constructor(private brain: Brain) {}
  async run(feature: string): Promise<string> {
    return this.brain.complete(STEP_SYSTEM, feature);
  }
}

export class ForgeOrchestrator {
  private feature: FeatureAgent;
  private steps: StepDefinitionAgent;

  constructor(brain: Brain) {
    this.feature = new FeatureAgent(brain);
    this.steps = new StepDefinitionAgent(brain);
  }

  /** The assembly line: requirement -> .feature -> .steps.ts */
  async run(requirement: string, context: AppContext): Promise<ForgeResult> {
    const feature = await this.feature.run(requirement, context);
    const steps = await this.steps.run(feature);
    return { feature, steps };
  }
}
