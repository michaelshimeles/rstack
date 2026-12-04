---
name: code-structure
description: Use when multiple workflows duplicate the same operational logic, when deciding what belongs in actions vs shared services, or when refactoring repeated operational blocks across domain flows. Use when adding new features that share mechanics with existing ones.
---

# Code structure

The project's existing architecture wins. Keep its domain services,
repositories, transaction boundaries, and framework patterns when they fit.
Where it has no convention, split the code in two layers:

- **Actions (orchestration)** own what a product flow means: business rules,
  state transitions, auth and ownership checks, failure classification,
  retries the user sees, user-facing errors.
- **Services (shared mechanics)** own how to do one operation reliably:
  provider and SDK calls, command execution, health checks, and a structured
  result.

Extract when several callers repeat the same mechanics, when a fix in one flow
would have to be copied to the others, or when a single caller gets a concrete
benefit (testing, provider isolation, transactions). Name that benefit before
adding a layer. Repetition alone in two short lines is not a reason.

Service functions:

- Take everything they need as explicit parameters, including injected clients
  or repositories, and hide no global state.
- Return structured results (`{ ready, previewUrl }`) and make failure explicit
  with typed results or documented exceptions.
- Stay small and composable (`prepareRepo`, `installDependencies`,
  `runBuild`) rather than one call that does everything, so each flow picks
  strict or relaxed behavior.
- State which writes they make and who owns the transaction.

Migrating:

1. Find who owns policy, persistence, and transactions today.
2. Extract one cohesive operation that fits those owners.
3. Replace one caller and verify it, then replace the rest.
4. Keep auth, status transitions, error handling, and transaction behavior
   the same, then run the typecheck, lint, and tests.
