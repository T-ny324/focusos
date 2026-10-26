# applications

Lightweight job pipeline: company, role, stage, next action, deadline. Enough to make "send 2 applications"
a trackable daily item. Not a CRM.

## Events
- Publishes: `ApplicationUpdated` (with `newly_applied=True` when a row first reaches `applied`).
- Consumes: none.
