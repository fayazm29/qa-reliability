// onboarding.spec.ts — AFTER (Playwright)
//
// The same critical journey, migrated. The wins are concrete, not stylistic:
//   - web-first assertions auto-retry on the condition, killing fixed cy.wait()
//   - request context lets us seed/simulate without a UI round-trip
//   - role/label locators are resilient to markup churn vs data-cy hooks
//   - trace viewer gives a step-by-step replay when CI fails (debuggability)
//
// Run: npx playwright test onboarding.spec.ts

import { test, expect, request as pwRequest } from '@playwright/test';

const tenant = `acme-${Date.now()}`;

test.describe('Tenant onboarding to first conversation', () => {
  test('full journey: signup -> provision -> workflow -> inbound call -> inbox', async ({ page, baseURL }) => {
    // 1. Sign up
    await page.goto('/signup');
    await page.getByLabel('Company name').fill(tenant);
    await page.getByLabel('Email').fill(`${tenant}@example.com`);

    const createTenant = page.waitForResponse(
      (r) => r.url().includes('/api/tenants') && r.request().method() === 'POST',
    );
    await page.getByRole('button', { name: 'Create account' }).click();
    expect((await createTenant).status()).toBe(201);

    // 2. Provisioning — web-first assertion auto-retries until "Ready", no magic timeout
    await expect(page.getByTestId('provision-status')).toHaveText('Ready', {
      timeout: 30_000,
    });

    // 3. Create a workflow
    await page.goto('/workflows/new');
    await page.getByLabel('Workflow name').fill('Inbound caller triage');
    await page.getByLabel('Trigger').selectOption('inbound_call');
    await page.getByRole('button', { name: 'Save workflow' }).click();
    await expect(page.getByText('Workflow saved')).toBeVisible();

    // 4. Simulate the inbound call via API request context — no UI detour
    const api = await pwRequest.newContext({ baseURL });
    const sim = await api.post('/api/_test/simulate-call', {
      data: {
        tenant,
        from: '+441170000000',
        transcript: 'Hi, I need a quote for boiler servicing.',
      },
    });
    expect(sim.ok()).toBeTruthy();

    // 5. Conversation appears in the inbox, classified correctly
    await page.goto('/inbox');
    const firstRow = page.getByTestId('conversation-row').first();
    await expect(firstRow).toBeVisible(); // auto-retries, no flaky implicit wait
    await firstRow.click();
    await expect(page.getByTestId('conversation-intent')).toContainText('new_lead');

    await api.dispose();
  });
});
