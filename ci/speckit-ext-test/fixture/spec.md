# Approved test fixture specification (CI fixture only)

FR-001: The browser form creates an order with a nonempty item and positive integer quantity. The confirmation shows the requested item and quantity.

FR-002: POST /api/orders persists the same item and quantity in SQLite; GET /api/orders/<id> returns the persisted record.

FR-003: Invalid quantity (zero or negative) returns HTTP 400 and creates no row.

REG-001: Previously created orders remain readable after another order is created.

SC-001: Browser submit, API confirmation and direct database comparison.
SC-002: Invalid request; no database side effect.
SC-003: Existing data remains unchanged.

The fixture uses no real user data or external services. Approval and independent review inputs are explicitly synthetic test fixtures for exercising the gate, never evidence of independent agent execution.
