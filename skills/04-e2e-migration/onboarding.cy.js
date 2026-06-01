// onboarding.cy.js — BEFORE (Cypress)
//
// Critical journey: tenant signs up -> provisions -> creates a workflow ->
// an inbound call is simulated -> the conversation appears in the inbox.
//
// This is the existing frontend E2E style. It works, but note the friction
// flagged in MIGRATION.md: cy.wait() guesses, brittle chained retries, and
// no first-class multi-tab / network-stub ergonomics.

describe('Tenant onboarding to first conversation', () => {
  const tenant = `acme-${Date.now()}`;

  beforeEach(() => {
    cy.intercept('POST', '/api/tenants').as('createTenant');
    cy.intercept('GET', '/api/inbox*').as('loadInbox');
  });

  it('signs up and provisions a tenant', () => {
    cy.visit('/signup');
    cy.get('[data-cy=company-name]').type(tenant);
    cy.get('[data-cy=email]').type(`${tenant}@example.com`);
    cy.get('[data-cy=submit]').click();
    cy.wait('@createTenant').its('response.statusCode').should('eq', 201);
    cy.get('[data-cy=provision-status]', { timeout: 30000 })
      .should('contain', 'Ready');
  });

  it('creates a workflow', () => {
    cy.visit('/workflows/new');
    cy.get('[data-cy=workflow-name]').type('Inbound caller triage');
    cy.get('[data-cy=trigger-select]').select('inbound_call');
    cy.get('[data-cy=save-workflow]').click();
    cy.contains('Workflow saved').should('be.visible');
  });

  it('surfaces an inbound call in the inbox', () => {
    // Simulate the call via the test hook the backend exposes.
    cy.request('POST', '/api/_test/simulate-call', {
      tenant,
      from: '+441170000000',
      transcript: 'Hi, I need a quote for boiler servicing.',
    });
    cy.visit('/inbox');
    cy.wait('@loadInbox');
    // Brittle: relies on the row being rendered within an implicit retry window.
    cy.get('[data-cy=conversation-row]').first().click();
    cy.get('[data-cy=conversation-intent]').should('contain', 'new_lead');
  });
});
