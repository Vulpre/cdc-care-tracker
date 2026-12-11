"""
Starting Help Center content. After this runs, FAQs are managed in the
Django admin (Help Center → FAQs); edit them there, not here.
"""
from django.db import migrations

CATEGORIES = [
    # slug, name, icon, description
    ('getting-started', 'Getting started', 'fa-rocket', 'What the app does and how to find your way around.'),
    ('account', 'Your account', 'fa-circle-user', 'Signing up, logging in, passwords and your field office.'),
    ('attendance', 'Daily attendance', 'fa-clipboard-user', 'Taking roll call and fixing past days.'),
    ('children', "Children's records", 'fa-children', 'Adding, finding and updating child profiles.'),
    ('flags', 'Flags and follow-ups', 'fa-flag', 'Marking children who need attention.'),
    ('reports', 'Monthly reports', 'fa-chart-pie', 'Exporting the ECCD attendance report.'),
    ('troubleshooting', 'Fixing common problems', 'fa-screwdriver-wrench', 'When something does not work as expected.'),
]

# key, category slug, question, answer, keywords, popular, related keys
FAQS = [
    # ── Getting started
    ('what', 'getting-started', 'What is CDC Care Tracker for?',
     'It helps day care workers at Child Development Centers keep track of the children in their care.\n\n'
     'You can take daily attendance, keep each child\'s profile up to date, flag children who need a follow-up, '
     'and export the monthly ECCD attendance report as Excel or PDF.',
     'about purpose overview', False, ['first-steps', 'navigate']),
    ('first-steps', 'getting-started', 'I just got access. What should I do first?',
     '1. Go to Children and add each child in your center.\n'
     '2. Go to Daily attendance and mark today\'s roll call.\n'
     '3. At the end of the month, open Reports and export the attendance report.\n\n'
     'You only add each child once. After that, attendance takes a minute a day.',
     'start begin setup new first time onboarding', True, ['add-child', 'take-attendance', 'export-report']),
    ('navigate', 'getting-started', 'How do I move between pages?',
     'On a computer, use the menu on the left: Dashboard, Daily attendance, Children, Search, Flags and Reports.\n\n'
     'On a phone, use the bar at the bottom of the screen. Search, Help and Log out are the icons at the top right.',
     'menu sidebar navigation tabs phone mobile bottom bar', False, ['dashboard', 'phone']),
    ('dashboard', 'getting-started', 'What does the Dashboard show?',
     'The Dashboard is your overview for today: how many children are enrolled, how many are marked present or absent, '
     'how many are left to mark, and how many open flags need attention.\n\n'
     'It also shows the last 7 days of attendance and the most recent children, flags and attendance entries.',
     'home overview summary stats chart today', False, ['take-attendance', 'what-flag']),
    ('phone', 'getting-started', 'Can I use it on my phone?',
     'Yes. The app works in your phone\'s web browser, so there is nothing to install. '
     'Open the same address you use on a computer and log in.',
     'mobile android iphone tablet install app', False, ['navigate']),

    # ── Account
    ('signup', 'account', 'How do I create an account?',
     'Select Create account on the home page or the login page. Choose your field office, enter your name, username, email and a password.\n\n'
     'We then email you a 6-digit code to confirm your email address. After that, an administrator approves your account before you can log in.',
     'register sign up new account join', True, ['code', 'approval', 'field-office']),
    ('code', 'account', "I didn't get the 6-digit verification code.",
     'Check your spam or junk folder first. Emails from new senders often land there.\n\n'
     'If it is not there, select "send a new code" on the verification page. You can ask for a new code once a minute, and each code works for 10 minutes.\n\n'
     'If you typed the wrong email address, select "Start over" and sign up again with the right one.',
     'otp verification email code spam not received missing resend expired', True, ['signup', 'approval']),
    ('approval', 'account', 'Why is my account waiting for approval?',
     'Every new account is checked by an administrator before it can be used. This keeps children\'s records private to approved staff.\n\n'
     'You will get an email as soon as your account is approved. If it has been more than a few working days, use Contact support at the bottom of this page.',
     'pending approve approved waiting admin activate cannot log in', True, ['signup', 'cant-login']),
    ('login', 'account', 'Can I log in with my email instead of my username?',
     'Yes. On the login page, type either your username or your email address, then your password.',
     'username email sign in log in', False, ['forgot-password', 'cant-login']),
    ('forgot-password', 'account', 'I forgot my password. How do I reset it?',
     'On the login page, select "Forgot password?" and enter the email address on your account. '
     'We will email you a link to choose a new password. The link expires after a while, so use it soon.\n\n'
     'Already logged in? Choose Change password in the menu. It sends you the same email.',
     'reset password forgot change password link', True, ['cant-login', 'login']),
    ('field-office', 'account', 'What is a field office, and can I change mine?',
     'Your field office decides which children you see. Each field office keeps its own separate records.\n\n'
     'You pick it when you sign up. To move to a different field office, contact an administrator. '
     'They can change it for you. You can see your current field office on My profile.',
     'district office ayala sta barbara sta maria tetuan culianan curuan vitali change switch wrong', False, ['missing-children', 'signup']),
    ('logout', 'account', 'How do I log out?',
     'On a computer, select Log out at the bottom of the left menu. On a phone, tap the log out icon at the top right. '
     'Always log out on shared computers.',
     'sign out log out shared computer', False, []),

    # ── Attendance
    ('take-attendance', 'attendance', "How do I take today's attendance?",
     'Open Daily attendance. Every child is listed with Present selected. Tap Absent for each child who is not there, then select Save Attendance.\n\n'
     'Tip: use "Mark All Present" or "Mark All Absent" first if most children share the same status.',
     'roll call present absent mark save daily', True, ['past-date', 'change-attendance']),
    ('past-date', 'attendance', 'Can I record attendance for a past day?',
     'Yes. On Daily attendance, change the date at the top, or use the arrows to step back a day. Then mark the children and save.\n\n'
     'You cannot record attendance for future dates.',
     'yesterday previous date backdate missed day late future', False, ['change-attendance', 'take-attendance']),
    ('change-attendance', 'attendance', 'I made a mistake. How do I fix attendance I already saved?',
     'Open Daily attendance and pick the date you want to fix. The saved statuses are shown. Change the ones that are wrong and select Update Attendance.\n\n'
     'The app warns you before replacing a day that was already saved, so you don\'t overwrite it by accident.',
     'edit fix correct wrong mistake overwrite change undo', True, ['past-date']),
    ('unmarked', 'attendance', 'What happens to children I don\'t change?',
     'Every child starts as Present. When you save, any child you did not switch to Absent is saved as Present.',
     'default present unmarked blank', False, ['take-attendance']),

    # ── Children
    ('add-child', 'children', 'How do I add a child?',
     'Open Children and fill in the form: first name, last name, date of birth, gender, barangay and home address. Then select Save Child Record.\n\n'
     'The child appears in Daily attendance straight away.',
     'enroll new child register child add profile', True, ['edit-child', 'find-child']),
    ('edit-child', 'children', "How do I update a child's details?",
     'Open the child\'s record (from Children or Search), select Edit Record, change what you need, and save.',
     'edit update change details address name birthday', False, ['add-child', 'delete-child']),
    ('delete-child', 'children', 'How do I remove a child who left the center?',
     'Open the child\'s record and select Delete, then confirm.\n\n'
     'This permanently removes the child together with their attendance history and flags, and it cannot be undone. '
     'If you still need their attendance for a report, export that month\'s report first.',
     'remove delete transfer left graduated archive', False, ['export-report']),
    ('find-child', 'children', 'How do I find a child quickly?',
     'Use Search. You can type part of a first name, last name, barangay or address.',
     'search find look up filter name barangay', False, ['missing-children']),
    ('child-record', 'children', "What can I see on a child's record?",
     'The record shows the child\'s details, their 5 most recent attendance entries, and their flags: open ones and ones already resolved.',
     'profile details history record page', False, ['what-flag', 'edit-child']),

    # ── Flags
    ('what-flag', 'flags', 'What is a flag?',
     'A flag marks a child who needs a follow-up. There are four kinds: Absence streak, Underweight, Illness and Behavioral.\n\n'
     'Open flags show on the Dashboard and on the child\'s record until you resolve them.',
     'alert warning follow up concern absence streak underweight illness behavioral', True, ['add-flag', 'resolve-flag']),
    ('add-flag', 'flags', 'How do I flag a child?',
     'Open Flags, choose the child and the kind of flag, add a short note about what you noticed, and select Save Flag Alert.',
     'create flag add flag report concern note', False, ['what-flag', 'resolve-flag']),
    ('resolve-flag', 'flags', 'How do I close a flag once it is handled?',
     'On the child\'s record, select Mark as Resolved on the flag. You can also select Resolve next to it on the Reports page. Resolved flags stay in the child\'s history.',
     'resolve close done handled finish clear', False, ['what-flag']),

    # ── Reports
    ('export-report', 'reports', 'How do I get the monthly attendance report?',
     'Open Reports, choose the month and year, then select Excel or PDF to download. Select Preview to check it on screen first.\n\n'
     'The report is the ECCD attendance grid for that month, with totals, a legend and a signature block.',
     'report monthly eccd export download excel xlsx pdf print', True, ['print-report', 'empty-report']),
    ('print-report', 'reports', 'How do I print the report?',
     'Download the PDF. It is set up for landscape A4 paper. Open it and print as usual. '
     'You can also open Preview and print from your browser.',
     'print paper a4 landscape pdf', False, ['export-report']),
    ('empty-report', 'reports', 'Why is my report empty or missing days?',
     'The report only includes attendance that was saved for that month. Check that you picked the right month and year, '
     'and fill in any missed days on Daily attendance, then export again.',
     'blank empty missing days zero wrong month', False, ['past-date', 'export-report']),

    # ── Troubleshooting
    ('cant-login', 'troubleshooting', "I can't log in.",
     'Check these in order:\n\n'
     '1. Your username or email and password are typed correctly (watch for Caps Lock).\n'
     '2. If you just signed up, you must enter the 6-digit email code and then wait for an administrator to approve you.\n'
     '3. If you forgot your password, select "Forgot password?" on the login page.\n\n'
     'Still stuck? Use Contact support below.',
     'login failed incorrect password locked out cannot sign in error', True, ['forgot-password', 'approval', 'code']),
    ('missing-children', 'troubleshooting', "I can't see a child I know was added.",
     'Each field office has its own records, so you only see children added under your field office. '
     'If a child was added by someone in another field office, you will not see them.\n\n'
     'If you think your account is set to the wrong field office, contact an administrator.',
     'missing child not showing disappeared gone wrong office', False, ['field-office', 'find-child']),
    ('logged-out', 'troubleshooting', 'Why was I sent back to the login page?',
     'This happens when your login expires (after about two weeks), when you log out in another tab, or when your browser clears its cookies. Log in again to continue.',
     'session expired logged out kicked out timeout', False, ['cant-login']),
    ('page-error', 'troubleshooting', 'A page shows an error or does not load.',
     'Refresh the page first. If that does not help, log out and log back in. '
     'If the problem continues, use Contact support and tell us which page you were on and what you selected.',
     'error broken not loading blank page bug crash', False, []),
]


def seed(apps, schema_editor):
    if schema_editor.connection.alias != 'default':
        return  # FAQ tables only exist in the default database
    FAQCategory = apps.get_model('MyNewApp', 'FAQCategory')
    FAQ = apps.get_model('MyNewApp', 'FAQ')
    cats = {}
    for i, (slug, name, icon, desc) in enumerate(CATEGORIES):
        cats[slug], _ = FAQCategory.objects.get_or_create(
            slug=slug, defaults={'name': name, 'icon': icon, 'description': desc, 'order': i * 10})
    by_key = {}
    for i, (key, cat, q, a, kw, popular, _rel) in enumerate(FAQS):
        by_key[key] = FAQ.objects.create(category=cats[cat], question=q, answer=a, keywords=kw,
                                         is_popular=popular, order=i * 10)
    for key, *_rest, rel in FAQS:
        if rel:
            by_key[key].related.set([by_key[k] for k in rel])


def unseed(apps, schema_editor):
    if schema_editor.connection.alias != 'default':
        return
    apps.get_model('MyNewApp', 'FAQCategory').objects.filter(slug__in=[c[0] for c in CATEGORIES]).delete()


class Migration(migrations.Migration):
    dependencies = [('MyNewApp', '0012_help_center')]
    operations = [migrations.RunPython(seed, unseed)]
