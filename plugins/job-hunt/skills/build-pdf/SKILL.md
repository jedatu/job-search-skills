---
name: build-pdf
description: Use after tailor-resume or cover-letter, when the applicant needs the resume or cover letter as a PDF to upload, or says build the PDFs. Renders resume.md and cover-letter.md to PDF beside the markdown and copies them to the Library.
---

# build-pdf

`scripts/build_pdf.py` renders. Nothing in the PDF is written here: it is the markdown, laid out. Needs `reportlab` (`pip install reportlab`).

## Inputs

- Vault path and an application folder: `applications/YYYY-MM/<company>-<role>/` with `resume.md` and, for the letter, `cover-letter.md`.
- The letter takes its name and contact line from the `resume.md` beside it, or from `profile/resume-em.md` when there is none. If neither exists the script exits 2. Say what is missing and stop.
- The check-resume skill, in this plugin. The resume build runs it.

## Steps

1. Run `check-resume` first if `resume.md` changed since it last passed. Never render a resume that fails it.
2. Resume: `python3 scripts/build_pdf.py resume --vault <vault> applications/YYYY-MM/<company>-<role>`. It writes `resume.pdf` beside the markdown, runs check-resume with the PDF present, and renames it to the upload name when both pass. Two pages is the rule. If it reports another count, go back to `tailor-resume` and drop the weakest bullets or restore them. Never shrink the type or the margins.
3. Letter: `python3 scripts/build_pdf.py letter --vault <vault> applications/YYYY-MM/<company>-<role> [--date "Month D, YYYY"]`. One page. It reports body words and warns at 350 or more. If it runs long, cut content in `cover-letter`. The date defaults to today, so pass `--date` when the letter is for another day.
4. Both at once: `python3 scripts/build_pdf.py all --vault <vault> applications/YYYY-MM/<company>-<role>`.
5. Upload name: when a PDF passes its checks, the script renames it to `<Name>-<Company>-resume|cover-letter-YYYY-MM-DD-HHMM.pdf`, the file the applicant uploads, and removes the older one of that kind. A failing PDF keeps the plain `resume.pdf` or `cover-letter.pdf` name. check-resume and the ready gate read the renamed file. The time is the machine's local time, so in the cloud run it with `TZ` set to the applicant's time zone. Add `--library <folder>` to copy it there too. In the Project, the folder is `/mnt/project-files/pdfs/<application-folder>/`. Attach the files to the reply.
6. Tell the applicant the PDF is for uploading and that they submit by hand. Record the render with `track-application`.

## Rebuild on request

PDFs are never the record. When the applicant has deleted them or asks for them again, run `build_pdf.py all --vault <vault> applications/YYYY-MM/<company>-<role>` for each packet they name, then check-resume. On the applicant's Mac this writes beside the markdown. In a cloud session with the computer linked, render in the cloud and copy each PDF into the packet folder with `device_commit_files`; the page count there may differ slightly, so on a close count rebuild on the Mac.

## Layout, and why

- One column, Arial (Liberation Sans, then Helvetica, when Arial is missing). Section headings centered. Employer in capitals, dates right-aligned and spelled out, the title line in bold. A labeled skills line prints its label in bold, one line per label.
- Plain text only: contact details on a resume are not links. Workday put link annotations into a job description.
- Uncompressed PDF. Workday's upload endpoint refused a compressed resume.
- The letter's LinkedIn link uses `https://www.` because some boards fail without it.
- Page counts depend on the font. Without Arial or Liberation Sans the Helvetica fallback is narrower and may fit more. The script prints the font it used. Build on the machine where the applicant will check the result when a count is close to the limit.

## Hard limits

- PDFs are never committed. The markdown is the record of what was sent. Library copies live in the Project, never in git.
- No applicant data in this skill. Never send or submit anything.

## Verification

- Exit 0 and the printed page counts: two for the resume, one for the letter.
- The resume run shows check-resume PASS with the PDF beside the markdown.
- `python3 -I tests/run_tests.py` runs offline against `examples/vault`.
