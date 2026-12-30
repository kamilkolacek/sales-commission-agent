# Changelog

All notable changes to sales-commission-agent are recorded here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project
aims to use [Semantic Versioning](https://semver.org/spec/v2.0.0.html). No version has been
tagged yet; 0.1.0 below is the proposed first release.

## [Unreleased]

### Added

- **Narrated video:** `media/Sales Commission Agent Step-by-Step Video.mp4`, a 2 minute 19 second
  step-by-step walkthrough of the Oct 31, 2026 sample run with narration and subtitles, linked from a new
  "Watch it run" section in the README beside the 30-second overview.
- **Client docs:** `client docs/` with an executive memo, a controls and risk memo, a 9-slide board
  presentation, a 2-page commission dashboard, an 11-slide client pitch deck with a 4-week pilot, and an
  overview and instructions guide. PDFs throughout, Markdown copies of the memos and guide, and
  editable PowerPoint for the decks. Every figure comes from the Oct 31, 2026 sample run.

## [0.1.0] - 2026-12-28

First working version: recomputes every commission payout line for Lumina Streaming Co.'s five AEs
from the FY2026 plan, the CRM and the cash files, with Claude Code judging managers' exception
requests and a person approving every call.

### Added

- **Sample data:** the synthetic FY2026 AE plan and its terms, five AEs, 31 deals, ten exception
  requests, five commission runs and the payroll register, plus the four cash files from the DSO
  agent unchanged. Answer keys for every request, deal, AE and payout line, written by
  `tools/reference_calc.py` independently of the agent.
- **Stage 1, load and tie out:** every statement line, deal, customer and first invoice ties, and
  statements add up to the payroll register (UNSUPPORTED_PAYMENT for Dana Ortiz's $750).
- **Stage 2, plan terms and defaults:** `plan_terms.csv` checked against the plan's own words
  (TERMS_MISMATCH stops the run); deal type, credit, rate, base, booking date and payout runs per deal.
- **Stage 3, exception review:** the `/exception-review` command, the `approve` step with approver,
  date, note and log, and a reviewed sample set. Only approved calls change a default.
- **Stage 4, payouts:** quota credit with ramp quotas, marginal accelerators, SPIFs, clawbacks and
  clawback risk from AR aging, and a line-by-line comparison with payroll (`findings.csv`,
  `rep_summary.csv`, `review_queue.csv`).
- **Stage 5, corrections and memo:** `next_run_corrections.csv`, checked to turn the draft run into
  the recomputed total, and a DRAFT `audit_memo.md` for the VP Finance and the Compensation
  Committee. A saved sample run for Oct 31, 2026 in `examples/sample-run/`.
- README, CLAUDE.md, HUMAN_IN_THE_LOOP.md, SECURITY.md and the MIT license.
- 100 tests with `unittest`, numbered 1 to 9 as in the build plan.

### Security

- Every CSV the agent writes escapes text that starts with `=`, `+`, `-`, `@`, a tab or a carriage
  return, so a manager's reason or a customer name can't run as a spreadsheet formula.
