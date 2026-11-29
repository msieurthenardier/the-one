# Squawk 0454: Re-budget the layout, connectors and three slightly-over lanes from the sortie 23 quiet reading

**Status**: open
**Type**: servicing
**Severity**: routine
**Reported**: 2026-11-29
**Completed**: —

## Report
The sortie 23 debrief's full `--parallel 3` run started on a quiet host (1-minute load 1.01; the host does not idle lower). It finished green, `rc=0 total=3379s`, with five lanes off budget:

| Lane | Wall (s) | Budget (s) | Note |
|---|---|---|---|
| layout | 611 | 240 | standing outlier, provisional since sortie 21 (599 there) |
| connectors | 150 | 300 | new lane, provisional |
| contracts-controls | 545 | 540 | over by 1% |
| providers | 430 | 420 | over by 2% |
| shared | 436 | 420 | over by 4% (424 in sortie 21) |

Re-budget `layout` and `connectors` from this reading. For the three that are over by a few percent, raise them only if a second quiet reading agrees. Record the history in `the_one/agents.md` "Browser test lanes, budgets and run policy".

## Evidence
- `scripts/run-tests.sh` — `declare -A BUDGET=(` table.
- Debrief run log: `PARALLEL_RESULT rc=0 total=3379s lanes=25 failed=-`. Summarised in `sorties/23-connectors-per-agent/flight-debrief.md`, Test metrics.
- Quiet-host rule: squawk 0259 and CLAUDE.md "Host policy".

## Corrective Action

## Verification

## Sign-Off
**Reviewer**:
**Verdict**:
**Commit**:
