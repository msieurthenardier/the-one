Route (mission and flight, sortie, or squawk number):

Read [CONTRIBUTING.md](https://github.com/msieurthenardier/the-one/blob/main/CONTRIBUTING.md). A pull request that was not built through the Mission Control plugin is closed without merge.

- [ ] Planned and built with the Mission Control plugin
- [ ] Artifacts included
  - Flight or sortie: `flight.md`, `legs/`, `flight-log.md`, `flight-briefing.md`, `flight-debrief.md`
  - Squawk: the completed squawk file with its sign-off
- [ ] Independent Reviewer sign-off recorded (not the implementing agent)
- [ ] `make gate` (standard, Chromium only; the tooling runs both engines or the full suite when the change needs it, so a harness change needs only `make gate`; `make gate-release` for a release) run on Linux or WSL2. Result:
- [ ] `ruff check` and `ruff format --check` clean
