# Security Policy

sales-commission-agent is an open-source demo with synthetic data. It recomputes commission
and drafts corrections for a person to review. It runs on your own computer, never changes payroll,
never messages anyone and never writes to a CRM.

## Supported versions

There are no numbered releases yet. Only the latest code on the `main` branch is supported, and
security fixes go there.

| Version | Supported |
|---|---|
| `main` (latest) | Yes |
| Older commits | No |

## Reporting a vulnerability

Please report security problems privately, not in a public issue:

1. Go to the repo's **Security** tab on GitHub.
2. Click **Report a vulnerability**.
3. Describe the problem, the steps to reproduce it, and what an attacker could do with it.
   Use synthetic data in your report, never a real comp plan or real pay data.

Please don't share the details publicly until a fix is out.

## What to expect after a report

- **Acknowledgment** within 7 days.
- **First assessment** within 14 days: whether it's confirmed, how serious it is, and the plan.
- **Fix** on `main` as soon as practical, with credit to you in the advisory if you'd like it.
- If the report isn't accepted, you'll get a short explanation.

This is a personal open-source project maintained in spare time, so these are targets rather
than guarantees.

## How the agent handles data

| What | How |
|---|---|
| Where it runs | Locally, on your computer. The Python code makes no network calls and needs no API key. |
| What it reads | The files in `data/`: the comp plan, plan terms, AE roster, CRM bookings, customers, invoices, disputes, exception requests, commission statements and the payroll register. |
| What it writes | Files in `output/` (or the folder you choose) and, when a person approves, `data/approved_exceptions.csv` and `data/approval_log.csv`. Nothing else. |
| Payroll, CRM and reps | Never connected, never written to, never messaged. The corrections file and memo are drafts for people to act on. |
| What Claude Code sees | When you run `/exception-review`, Claude Code reads the comp plan, the exception requests and the deal, customer and invoice files it needs. That means deal values and the managers' requests are sent to Anthropic's model as part of your Claude Code session, under your Claude account's terms. The Python run (`python3 -m commission_audit ...`) sends nothing anywhere. |

## Keep real data and secrets out of the repo

- **This repo is public.** Pay data is confidential. Don't commit a real comp plan, quotas,
  commission statements, a payroll register, approved exceptions or any file from `output/`.
  `output/`, `data/approved_exceptions.csv` and `data/approval_log.csv` are in `.gitignore`, but
  check `git status` before every commit.
- Keep real data in a private copy of the repo, or outside the repo folder.
- Before sending real comp or pay data through `/exception-review`, check that your company's
  policy allows it to be processed by an AI service.
- Never commit secrets: API keys, tokens, passwords, connection strings or `.env` files. The agent
  doesn't need any.
- If you commit something sensitive by mistake, deleting it in a new commit is not enough, because
  it stays in the history. Remove it from the history and rotate any exposed secret.

## Known limitations

- **Spreadsheet formulas in text: handled.** Every CSV the agent writes escapes a text cell that
  starts with `=`, `+`, `-`, `@`, a tab or a carriage return by adding a leading apostrophe, so
  Excel or Google Sheets shows it as text instead of running it. Numbers are left alone.
  `output/exception_calls.csv` is written by Claude Code, not the agent; `/exception-review` tells it
  not to start a reason with those characters, and the approve step escapes it when it copies the calls.
- **Instructions hidden in data.** A manager's reason for a request could contain text that tries to
  steer Claude during `/exception-review`. Claude can't change a deal, an amount or a date, or add
  or drop a request (the approve step refuses a file that does), every call is approved by a person,
  and every rejection and every medium or low call goes to the review queue, so a manipulated call
  is visible.
- **Approvals record who approved, but don't verify it.** `approve` needs `--by "Name"` and saves
  that name, the date and a note on every approved call, and adds a line per call to
  `approval_log.csv`. The name is typed, not checked against a login, and the log is a plain file
  anyone with access to the folder can edit. For audit evidence, keep the folder access-controlled
  and keep your own sign-off.
- **A call edited after approval is ignored.** If a row in `approved_exceptions.csv` no longer
  matches its request (deal, type or treatment), the run treats it as not approved.
