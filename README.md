# MilestoneDesk

Grant milestones reviewed against a rubric that was frozen before the work started.

Grant programs usually break down at review time, not at funding time. The
criteria were written loosely months earlier, the reviewer has changed, and
the grantee and the grantor end up arguing about what "done" meant.
MilestoneDesk moves that argument to the start: the grantor writes 1-5
concrete criteria when the milestone is created, and those exact criteria are
what GenLayer validators judge later. Nobody can quietly move the goalposts,
including the grantor.

## What's live

- Contract (Studionet, chain 61999): `0x13c31201d0685dEF461146dc88cC01216eB0Ad33`
- Deploy transaction: `0x469783fbab8965bc35c0ee2386f06cb6c63e2a55abfa5ca5f195aa847dd00b77`
- Studio: https://studio.genlayer.com/?import-contract=0x13c31201d0685dEF461146dc88cC01216eB0Ad33
- Explorer: https://explorer-studio.genlayer.com/address/0x13c31201d0685dEF461146dc88cC01216eB0Ad33

## How the work is split

This is the design decision that matters most. Validators only decide the
part that genuinely needs judgment, and deterministic code keeps everything
else.

| Decided by validators | Decided by the contract |
|---|---|
| For each frozen criterion: does the evidence show `MET`, `PARTIAL` or `UNMET`? | Roles, revision limit, payout arithmetic, finality, audit trail |

The non-deterministic block returns one small, fixed-shape value such as
`MET,MET,UNMET`. The validator function checks that value against the rubric
first, then re-runs the review independently and only agrees if it reaches
the same verdicts. Validators never choose a number, so a reviewer can't be
talked into a bigger payout — the contract computes `payout_bps` from the
verdicts itself (MET 100%, PARTIAL 50%, UNMET 0%, equal weights).

Evidence is treated as untrusted. The prompt tells the reviewer to ignore
instructions inside the evidence and not to credit claims the evidence
doesn't actually show, and the output is constrained to the three verdicts,
so an off-rubric answer is rejected rather than stored.

## Flow

1. `create_program(title, grantee)` — the caller becomes the grantor, and the
   two roles must differ.
2. `add_milestone(program_id, title, amount_units, criteria)` — grantor only.
   Criteria are separated by `||` and are frozen once stored.
3. `submit_evidence(milestone_id, evidence_url, evidence_text)` — grantee
   only, up to three revisions. The URL is optional; when present, validators
   fetch it themselves instead of trusting a summary.
4. `review(milestone_id)` — anyone can trigger it, because the outcome isn't
   in the caller's hands.
5. `finalize(milestone_id)` — grantor only. Locks the milestone and records
   `releasable_units`.

No money moves in this contract. It produces an auditable releasable amount
that a treasury, a multisig or an escrow contract can act on, which is how
most real grant programs would want it wired up.

## The app

`app/desk.py` is both a CLI and a local web dashboard, and it talks to the
deployed contract rather than to a copy of its data. `get_all()` returns the
whole desk in one read, so the dashboard needs no indexer.

```bash
pip install genlayer-py eth-account   # genlayer-py 0.19 RC line for Studionet
python3 app/desk.py state             # read the live contract, no key needed
python3 app/desk.py serve             # dashboard on http://127.0.0.1:8765
python3 app/desk.py --key-file ~/.config/genlayer-portal/wallet.key \
    call review '[1]'                 # any write, signed locally
```

Writes are limited to the five contract methods, fees are estimated from a
simulation of the actual call, and the app waits for consensus before it
reports a transaction.

## Studionet run, 21 December 2026

A full lifecycle with two different accounts, not a single happy path. Full
output is in `tests/studionet_results.json`.

1. Program "Coastal data grant 2026" created, then a 10,000-unit milestone
   with three criteria: at least five tide gauges reporting, readings on a
   free public dashboard, and hardware design files under an open-source
   licence.
2. The grantor tried to submit evidence for the grantee. The simulation
   failed and the milestone stayed `open` at revision 0, which is the role
   check doing its job.
3. The grantee submitted honest evidence: six gauges reporting, dashboard
   public, but the design files **not** published yet because of salt-water
   corrosion. Review returned `MET,MET,UNMET` and 6,666 bps. That verdict is
   the interesting one — the reviewers didn't reward a well-written excuse.
4. The grantee revised after publishing the files under the CERN Open
   Hardware Licence. Review returned `MET,MET,MET`, 10,000 bps, and the
   history kept both rounds.
5. `finalize` locked it at 10,000 releasable units.

Transactions: create `0x49a09664…`, milestone `0x165d4a78…`, evidence
`0x19d611da…`, review `0x24bd7998…`, revision `0xda0935d3…`, second review
`0x3591df7a…`, finalize `0x0bb0d110…`. All seven reached decided/accepted.

## Limits, honestly

- Studionet only, and the evidence in the test run is a written scenario with
  a fetched documentation page, not a real grant.
- Criteria carry equal weight. Weighted rubrics are a small change, but they
  also make the rubric harder for a grantee to reason about.
- A review can be re-run by anyone while a milestone is `submitted`, though
  the verdicts have to survive independent validator agreement each time.
- Free-text reasoning isn't stored on-chain, on purpose: paragraphs don't
  reach consensus reliably, and the verdicts plus the frozen criteria already
  explain the outcome.
