Feature: Claims API (Karate)

  Background:
    * url karate.properties['base.url'] || 'http://127.0.0.1:8765'

  @AC-1
  Scenario: over 500 needs approval
    Given path 'claims'
    And request { employee: 'Sam', amount: 501 }
    When method post
    Then status 201
    And match response == { id: '#number', employee: 'Sam', amount: '501', status: 'needs_approval' }

  @AC-3
  Scenario: zero amount is rejected
    Given path 'claims'
    And request { employee: 'Sam', amount: 0 }
    When method post
    Then status 422
