## What changed

<!-- One or two sentences. Link the issue this closes, if any: "Closes #12". -->

## Type of change

- [ ] Bug fix (behaviour changed, no new surface)
- [ ] New feature
- [ ] Refactor (no behaviour change)
- [ ] Documentation only
- [ ] Build / CI / dependency change

## How it was verified

<!-- Be specific and honest. "I ran X, it printed Y" beats "should work". -->

- [ ] Backend tests: `PYTHONPATH=backend python -m pytest tests -q`
- [ ] Frontend typecheck: `cd frontend && npx tsc --noEmit`
- [ ] Frontend build: `cd frontend && npm run build`
- [ ] Exercised the changed path against a running server (say what you clicked/called)
- [ ] Not verified — explain why below

## Checklist

- [ ] No secrets, tokens, `.env` files or media/cache output are included
- [ ] Existing features were not disabled to make this pass
- [ ] Documentation updated if behaviour or setup changed
- [ ] The change is limited to what the issue asked for

## Notes for the reviewer

<!-- Anything risky, unfinished, or blocked by hardware (Blender/Piper/YouTube). -->
