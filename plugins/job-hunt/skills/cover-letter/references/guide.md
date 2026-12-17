# Cover letter guide

A short, specific letter built only from approved wording. The resume carries the detail. The letter shows a busy reader that the applicant has what the posting asked for, so they read the resume and call. Examples here are fictional.

Why the letter is assembled and not written: drafted sentences drift past the record, for example a relocation offer the record does not make, or a metric that loses its qualifier. Every sentence in the letter is therefore approved wording, except the hook, which the applicant approves for each letter.

## Shape

```markdown
Dear [Name or Company hiring team],

I am a [summary bank opener, first letter lowercased]. [Approved hook, or nothing.] That is why I am applying for your [Role] role.

Here are a few examples of how my experience matches what you are looking for.

- **[Posting's term 1]:** [Bullet bank wording, copied exactly.]
- **[Posting's term 2]:** [Bullet bank wording, copied exactly.]
- **[Posting's term 3]:** [Bullet bank wording, copied exactly.]

Thank you for your consideration. I would welcome an interview and hope to hear from you. You can reach me at [phone] or [email].

Kind regards,
[Name]
```

- About 250 words of body. Under 350. Over 350, pick shorter bullets or fewer of them.
- One page.

## Parts

1. **Greeting.** The hiring manager's name, else "Dear [Company] hiring team," or "Dear Hiring Manager,". Never "To whom it may concern."
2. **Frame sentence.** "I am a" or "I am an", then the summary bank opener for the track with its first letter lowercased. Use the opener `resume.md` uses.
3. **Hook.** Optional. One or two sentences, the applicant's approved words. See below.
4. **Role line.** Always "That is why I am applying for your [Role] role." Never "applying to be your".
5. **Lead-in.** Always "Here are a few examples of how my experience matches what you are looking for."
6. **Bullets.** Three to five. Each answers one stated requirement: a bold label in the posting's own term, then one bullet bank wording copied exactly, using the wording for this kind of posting. Each fact ID once. No company facts in bullets. A requirement no bank wording answers is left to the resume and the interview. A gap bullet needs approved bank wording first.
7. **Close.** Always the standard close above, with phone and email from `profile/applicant.md`. No location, relocation, availability or reason for leaving.

## The hook

No hook is the default. Propose one only when the applicant asks. The hook is the only part that changes from letter to letter, so the applicant owns it.

- Find one specific fact about the company's current work: a launch, a feature, a stated direction, a reorganization, a published result. Find it outside the posting, verify it and keep the URL. Praise for a mission does not count.
- Draft one or two sentences: the fact, then what the applicant knows about that problem from the record, or a true personal reason the fact matters. Run the `no-ai-tells` pass.
- Propose it in the thread with the URL. The applicant tweaks it, approves it or says "no hook". Only their approved words go in the letter.
- If there is nothing true to say about the fact, propose another fact or no hook. A letter with no hook beats a forced one.

Example of an approved hook, after the frame sentence:

> Your same-day driver payouts, launched in March, make settlement speed central to your product. I have run payouts at that pace, and the failures that hurt are the retries nobody watches.

## Style for the hook

- First person, active voice. Warm, a little modest.
- No em dashes, parentheticals or setup colons.
- No filler: "passionate about," "great fit," "leverage my skills," "hit the ground running," "drive results," "synergies."
- Read it as an engineer would say it on a phone screen. If it sounds written, rewrite it.

## Final checks

- Frame sentence, bullets, lead-in and close are approved or fixed wording. `check` enforces this.
- Hook approved by the applicant, or none. A company fact in it has its URL in the reasoning file.
- Labels use the posting's terms.
- Company, role and greeting correct.
- About 250 words, under 350.
- The reply shows the two-column table from `cover_letter.py table`: letter text and the posting words it answers.

## PDF

`build-pdf` renders `cover-letter.pdf` beside `cover-letter.md`. The markdown holds the letter from the greeting through the signature. The PDF adds the name, contact line and date.
