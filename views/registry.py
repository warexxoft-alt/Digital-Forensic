"""One list of pages: navigation, access control, page help and the tutorial are all built from it."""
from dataclasses import dataclass

from views import activities, auth, deck, learn, progress, staff, support, tutorial

EVERYONE = ("student", "instructor", "admin")
STAFF = ("instructor", "admin")


@dataclass(frozen=True)
class Page:
    key: str
    section: str
    title: str
    icon: str
    fn: object
    roles: tuple
    summary: str
    steps: tuple


PAGES = (
    Page("home", "Home", "Dashboard", "🏠", progress.dashboard, EVERYONE, "Your scores, open timers and completion.",
         ("Cards show attempts, marks, average score and work awaiting marking.",
          "A yellow notice means a timer is running: finish that work first.",
          "Use the shortcut buttons to start practising.")),
    Page("tutorial", "Home", "Tutorial and glossary", "🎓", tutorial.show, EVERYONE, "Guided tour of the platform.",
         ("Step through the tour with Back and Next.", "Search the glossary for unfamiliar terms.")),
    Page("progress", "Home", "Progress and results", "📈", progress.my_progress, EVERYONE, "Your assessment record.",
         ("Charts use your best marked attempt for each item.", "The table lists every attempt with time taken.",
          "Download buttons appear only if an administrator allows them.")),
    Page("requests", "Home", "Requests and replies", "✉️", support.show, EVERYONE,
         "Ask questions, make requests and read the answers.",
         ("Users: submit a request, then follow it under My requests and history.",
          "Status is Pending until an administrator replies, then Answered; Closed requests stay in history.",
          "Administrators: search by user ID, username, request number or date, then respond.")),
    Page("notes", "Learn", "Lecture notes", "📚", learn.notes, EVERYONE, "Nineteen chapters of course notes.",
         ("Choose a chapter, then a section.", "Read the chapter before attempting its quiz.")),
    Page("toolbox", "Learn", "Evidence toolbox", "🧰", learn.toolbox, EVERYONE,
         "Hashes, timestamps, encodings and file signatures.",
         ("Pick a tool tab.", "Files are processed in memory and not stored.",
          "Compare a computed hash with the expected one to verify integrity.")),
    Page("quizzes", "Practise", "Quizzes", "❓", activities.quizzes, EVERYONE, "Timed, auto-marked chapter quizzes.",
         ("Choose a quiz and press Start. The clock cannot be paused.", "Each choice saves immediately.",
          "You have two attempts; answers are revealed after the last one.")),
    Page("exercises", "Practise", "Exercises", "📝", activities.exercises, EVERYONE, "Real-life workbook scenarios.",
         ("Choose a chapter and exercise, then Start.", "Read the scenario, answer each task and submit.",
          "An instructor marks written answers. Exercises marked ⚡ then unlock a quick auto-marked check.")),
    Page("labs", "Practise", "Labs", "🧪", activities.labs, EVERYONE, "Fifty practical case labs.",
         ("Start the lab, then work through the tasks in your virtual machine.",
          "Record answers per task; attach a supporting file if useful.", "Submit for instructor marking.")),
    Page("drills", "Practise", "Skill drills", "⚡", activities.skill_drills, EVERYONE, "Unlimited random practice.",
         ("Pick a topic and Start.", "Use the Evidence toolbox to check your method afterwards.")),
    Page("marking", "Teach", "Marking", "✅", staff.marking, STAFF, "Mark written work and give feedback.",
         ("Pick a submission from the queue.", "Read each answer, enter a score and feedback, then Save mark.")),
    Page("gradebook", "Teach", "Gradebook", "📊", staff.gradebook, STAFF, "Cohort results and item analysis.",
         ("Filter by user ID.", "The most-missed table shows what to re-teach.",
          "Use Allow a retake to void an attempt; this is audited.")),
    Page("deck", "Admin", "Training deck", "🎞️", deck.show, ("admin",), "The RSU training slides.",
         ("Choose a module or search.", "Move with Previous, Next or the slider.",
          "Amber notes flag points to check before teaching.")),
    Page("admin", "Admin", "Users and audit", "🛡️", staff.admin, ("admin",),
         "Approvals, roles, protection and audit.",
         ("Approve new registrations first.", "Change roles or reset passwords under Accounts.",
          "Set download rules and take encrypted backups under Protection and exports.")),
    Page("account", "Account", "Password", "🔑", auth.password, EVERYONE, "Change your password.",
         ("Enter the current password, then the new one twice.",)),
)


def for_role(role):
    return [p for p in PAGES if role in p.roles]
