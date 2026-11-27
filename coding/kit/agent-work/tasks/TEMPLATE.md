---
id: T0.0
exec: standard
test: tdd
---
<!-- exec: standard | risky.  test: tdd | light-check.  Keep every heading. Under 60 lines. -->

## Goal
<one or two sentences: what exists when this task is done>

## Cited IDs
- <kb-id>: <why it matters here, a few words>

## Files in scope
- <path or glob the task may change, tests included>

## Interfaces and signatures
<names, parameters, return types, errors. No full code.>

## Behaviours and edge cases to test
- <behaviour, from the acceptance criteria>
- <edge case>

## Verification commands
- python3 kb-tools/run_tests.py
- python3 kb-tools/run_tests.py lint

## Gates
- <what must stop and ask instead of being decided by the implementer>

## Done when
- [ ] all tests green, lint green
- [ ] <task specific check>
