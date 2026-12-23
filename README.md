# DFIR Academy

Streamlit teaching and assessment platform built from the course lab manual, lecture notes, student workbook
and the RSU 2026-2027 training deck.

## Run
Needs Python 3.10 or later.

    python -m venv .venv
    source .venv/bin/activate          # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    python manage.py create-admin      # first administrator; you choose the password
    streamlit run app.py

Open http://localhost:8501. Learners use **Pre-register**; an administrator approves them
under *Users and audit*. The administrator creates instructor accounts under *Add account*.

## What is inside
| Area | Content | Marking | Attempts |
|---|---|---|---|
| Quizzes | 19 chapters, 154 questions | Automatic | 2 |
| Exercises | 86 workbook exercises and cases | Instructor | 1 |
| Quick checks | 12 exercises with exhibit calculations | Automatic | 2 |
| Labs | 50 case labs | Instructor | 1 |
| Skill drills | Randomised practice | Automatic | Unlimited |

Drill scores count in reports and averages.

| Tutorial | Role-aware guided tour (opens at first sign-in), glossary, per-page help, tooltips | | |
| Training deck (admin only) | 52 slides: presenter, thumbnails, search, original .pptx download | | |

| Requests and replies | Numbered requests (REQ-000001), threaded history, Pending / Answered / Closed on both dashboards, admin search | | |

## Requests and replies
Students and instructors raise requests and see only their own. Administrators answer all of them and can search by
user ID, username, request number, date raised or words, and export the results. A reply marks a request Answered; a
follow-up makes it Pending again. Requests are never deleted; erasing a person's data blanks the text of their requests.
Messages are encrypted at rest. There are no e-mail notifications: the menu shows a count. Dates use `DFIR_TZ`
(default Africa/Lagos).

## Roles
- **Student:** learn, attempt, track progress, download own results only if an admin allows it.
- **Instructor:** also mark work, void an attempt for a retake, view the gradebook (export only if an admin allows it).
- **Admin:** also approve registrations, set roles, disable accounts, reset passwords, read the audit log.

Instructors and admins cannot mark their own work.

## Training deck
Only administrators see or open it; the check is repeated on every read. `protect` encrypts the slides.
Slides 27 (FTK Imager AD1) and 46 (VirtualBox NAT) carry "check before teaching" notes; the deck itself is unchanged.
To replace the deck (needs LibreOffice and poppler):

    python ingest_deck.py NEW_DECK.pptx
    python manage.py protect

Review notes are keyed by slide number in `ingest_deck.py`; update `REVIEW` for a new deck.

## Code layout
    app.py              sign-in, navigation, access check for every page
    views/registry.py   the single list of pages: roles, help text, tutorial steps
    views/              one module per screen
    dfir/               security, encryption, database, assessment, reports, deck, theme
    ingest*.py          import course documents and the slide deck
    manage.py           server administration
    tests/              automated tests

## Database
SQLite at `data/dfir.db` (override with `DFIR_DB`).
Tables: `users` (user ID such as DF-00002), `attempts` (item, timing, score), `responses`
(question number, answer, mark), `uploads`, `audit`.
Back up with `python manage.py backup backups/dfir.db.enc`; restore with `python manage.py restore FILE`.

## Security and data protection
- Passwords are hashed with scrypt; lockout, idle sign-out, server-side roles, parameterised SQL, upload checks, audit log.
- Names, e-mails, answers, files, feedback and quiz keys are encrypted in the database. Usernames, scores,
  timings and audit entries are not.
- `python manage.py protect` encrypts the course content and figures and removes the readable copies.
- The key is kept outside the application folder, so a copied or cloned folder cannot be read.
- Only administrators can download. Two switches under *Users and audit > Protection and exports* can
  allow student or instructor downloads (both off by default).
- Administrators can erase a person's data (*Accounts*).

### Protect a new installation
    python manage.py protect           # after installing, before going live
    python manage.py recovery-key      # print it, store it offline; without the key the data is lost
    python manage.py bind-machine      # optional: key file stops working on any other computer
Then delete the original download ZIP and the source .docx and .pptx files from the server: they are readable.

### Restrict the files to administrators
Linux (keeps the key with a locked service account):

    sudo sh scripts/harden.sh /opt/dfir_academy
    cd /opt/dfir_academy
    sudo -H -u dfirsvc .venv/bin/python manage.py protect
    sudo -H -u dfirsvc .venv/bin/python manage.py create-admin
    sudo -H -u dfirsvc .venv/bin/streamlit run app.py --server.headless true

Run `manage.py` as `dfirsvc` each time, otherwise it looks for a different key.
Windows: run `scripts\harden.ps1 -App C:\dfir_academy` in an elevated PowerShell.

### Screen protections for non-administrators
Copy, cut, right-click, drag, printing and common shortcuts are blocked; the screen blurs when the window
loses focus; every screen carries the viewer's user ID and time.

**These are deterrents, not guarantees.** No web application can stop screenshots, phone cameras, screen
recorders, browser developer tools or extensions. Anything displayed can be captured. For sensitive
examinations use supervised, locked-down exam computers (for example Safe Exam Browser).

### Limits of package protection
Anyone with administrator or root access to the server, or a full image of its disk, can recover the
key and the content. Use full-disk encryption, limit server accounts and protect backups.

## Before going online
- Serve only over HTTPS behind a reverse proxy (Nginx or Caddy) with WebSocket support, and rate-limit there.
  The app has no HTTPS, two-factor sign-in, CAPTCHA or e-mail verification of its own.
- Hosted secrets: `DFIR_MASTER_KEY` (the key, from `recovery-key`) and, for first run only,
  `DFIR_ADMIN_USER` and `DFIR_ADMIN_PASSWORD`. Never commit them or `content.json`.
- Hosts with temporary disks lose SQLite data on restart.
- PDF reports use a standard font; some accented letters may not print. Excel and CSV keep them.

## Assessment limits
The timer and marking are enforced by the server, but this is not proctoring: learners can read the
notes, use other sites or share answers. Use supervised sittings for graded examinations.

## Updating course material
    python ingest.py MANUAL.docx NOTES.docx WORKBOOK.docx     # needs pandoc
    python manage.py protect
Auto-marked checks are in `dfir/checks.py`; add a function and register it in `CHECKS`.
If an exercise's exhibits change, update its check too.

## Tests
    pip install pytest
    python -m pytest tests
