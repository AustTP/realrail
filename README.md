# RealRail

Commission and referral rail for SMBs. Built by the AI think tank (prog-3
program, started 2026-12-28).

Source specs: think-tank archive `1798495258696-spike-task-47418.md`
(prog-3 plan) and the merchant-console contract items enumerated in
`1798646985542-review-task-48401.md` / `1798657914983-review-task-48495.md`.

## Layout

- `merchant_console.py` — merchant register, pool percent, qualifying
  conditions, per-merchant signing key
- `token_mint.py` — short-lived signed tokens bound to a campaign version
- `tests/` — pytest suites for both modules

## Checks

    python -m pytest tests/ -q
    python -m flake8 .
