---
name: check-resume
description: Use before showing or saving any resume, and whenever another skill builds one. Fails any resume text that is not word for word in the bases or banks, plus house-style, pairing and page-count breaks. Strips bold first.
---

# check-resume

`scripts/check_resume.py` does the work. It reads files and changes nothing.

## Inputs

- Vault path, and one or more resume markdown files.
- Vault files: `profile/resume-em.md`, `bullet-bank.md`, `summary-bank.md`, `applicant.md`. `resume-ic.md` is used when it exists. If a required file is missing the script exits 2 and names it. Say what is missing and stop.

## Steps

1. `python3 scripts/check_resume.py --vault <vault> <resume.md> [more.md]`
2. On PASS, say so and pass along any `!` warnings.
3. On FAIL, show the failing lines. For wording the applicant has not approved, show the closest approved wording and the marked difference, then propose the fix in chat. Never edit a bank or a base to get a pass. New wording is agreed in chat first, then added to a bank with the applicant's approval.

## What it checks

- Summary sentences, skills, job headings, date lines, titles, education and bullets match the EM base, the IC base or a bank word for word. Only the header title is free text.
- One wording per fact ID and per summary slot. "Do not pair with" and "Requires" lines in the banks. Retired wordings fail. A set of quoted lines under one use prints together.
- Light bold: at most one bold span per bullet, none in the summary or skills.
- Skills lines may start with a label, such as `Cloud: AWS, Kafka.`. A label must appear on the EM or IC base. Every term after it is checked as usual.
- Style: no em dashes, parentheticals, first-person pronouns or banned filler words, en dashes only in date lines.
- Optional applicant rules from a `## Resume checks` section of `profile/applicant.md`: `- Off-resume employers: a, b`, `- Earliest year on a resume: YYYY`, `- Banned phrases: x, y`. Without the section those checks are skipped and the script warns.
- A PDF beside the markdown must be two pages. No PDF is a warning, not a failure.

## Verification

`python3 -I tests/run_tests.py` runs offline against `examples/vault`.
