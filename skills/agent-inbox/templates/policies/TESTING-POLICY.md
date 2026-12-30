# Testing Policy — {{PROJECT_NAME}}

## Iteration vs Handback
- **During iteration:** run only focused tests for the packages/files you touched (e.g. `{{TEST_CMD}}` scoped to the changed module/pattern).
- **At final handback:** run the full verification gate once on the clean commit before requesting merge/closure.

## Changed-code coverage
- New and modified executable behavior must ship with tests in the same card, including failure and recovery paths introduced by the change.
- At handback, explicitly list any uncovered changed statements and their disposition.
- Never lower an existing package/module coverage floor.

## Test order
- Local unit/integration tests and lint/vet checks run first.
{{LAB_TEST_ORDER_BULLET}}

## Evidence & hygiene
- Record exact commands run, commit SHA, pass/fail counts, and skipped tests in the card or evidence doc.
- Redirect verbose logs to a persistent file and inspect only `| tail -n 30` or `grep FAIL`.
- Never claim a test passed without checking the actual command output from the exact candidate SHA.
