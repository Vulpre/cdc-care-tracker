from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


# ── Field Office ─────────────────────────────────────────────
FIELD_OFFICE_CHOICES = [
    ('fo1', 'Field Office 1 — Ayala District'),
    ('fo2', 'Field Office 2 — Sta. Barbara District'),
    ('fo3', 'Field Office 3 — Sta. Maria District'),
    ('fo4', 'Field Office 4 — Tetuan District'),
    ('fo5', 'Field Office 5 — Culianan District'),
    ('fo6', 'Field Office 6 — Curuan District'),
    ('fo7', 'Field Office 7 — Vitali District'),
]

# Maps field office key → database alias used in settings.py
FIELD_OFFICE_DB_MAP = {
    'fo1': 'fo1_db',
    'fo2': 'fo2_db',
    'fo3': 'fo3_db',
    'fo4': 'fo4_db',
    'fo5': 'fo5_db',
    'fo6': 'fo6_db',
    'fo7': 'fo7_db',
}


class UserProfile(models.Model):
    """Extends the built-in User with a Field Office assignment."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    field_office = models.CharField(
        max_length=10,
        choices=FIELD_OFFICE_CHOICES,
        default='fo1',
        verbose_name='Field Office',
    )

    class Meta:
        verbose_name = 'User Profile'
        verbose_name_plural = 'User Profiles'

    def __str__(self):
        return f"{self.user.username} — {self.get_field_office_display()}"

    @property
    def db_alias(self):
        """Returns the database alias this user's children data lives in."""
        return FIELD_OFFICE_DB_MAP.get(self.field_office, 'default')


# ── Email verification (OTP) ─────────────────────────────────
class EmailVerification(models.Model):
    """
    One pending sign-up code per user. Only a keyed hash of the code is
    stored; the row is deleted once the email is verified.
    See MyNewApp/otp.py for issuing and checking codes.
    """
    user       = models.OneToOneField(User, on_delete=models.CASCADE, related_name='email_verification')
    code_hash  = models.CharField(max_length=128)
    created_at = models.DateTimeField(default=timezone.now)
    attempts   = models.PositiveSmallIntegerField(default=0)

    def __str__(self):
        return f"Email verification for {self.user.username}"


# ── Help Center (FAQ + support requests) ─────────────────────
# All FAQ content lives in these tables and is edited in the Django admin.
# The starting set of questions is loaded by migration 0012.
class FAQCategory(models.Model):
    name        = models.CharField(max_length=80)
    slug        = models.SlugField(max_length=80, unique=True,
                                   help_text='Used in links, e.g. /help/#attendance. Avoid changing it once published.')
    icon        = models.CharField(max_length=40, default='fa-circle-question',
                                   help_text='Font Awesome icon name, e.g. fa-clipboard-user')
    description = models.CharField(max_length=200, blank=True)
    order       = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers show first.')

    class Meta:
        ordering = ['order', 'name']
        verbose_name = 'FAQ category'
        verbose_name_plural = 'FAQ categories'

    def __str__(self):
        return self.name


class FAQ(models.Model):
    category     = models.ForeignKey(FAQCategory, on_delete=models.CASCADE, related_name='faqs')
    question     = models.CharField(max_length=200)
    answer       = models.TextField(help_text='Plain text. Leave a blank line between paragraphs.')
    keywords     = models.CharField(max_length=200, blank=True,
                                    help_text='Extra words people might search for, separated by spaces or commas.')
    related      = models.ManyToManyField('self', blank=True, symmetrical=False,
                                          help_text='Shown under the answer. If empty, other questions from the same category are shown.')
    is_popular   = models.BooleanField(default=False, help_text='Show under "Popular questions" and as suggestions.')
    is_published = models.BooleanField(default=True)
    order        = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers show first within the category.')
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['category__order', 'order', 'id']
        verbose_name = 'FAQ'
        verbose_name_plural = 'FAQs'

    def __str__(self):
        return self.question


class SupportRequest(models.Model):
    """A "Contact support" message from the Help Center. Admins are also emailed."""
    user       = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name='support_requests')
    name       = models.CharField(max_length=150)
    email      = models.EmailField()
    topic      = models.CharField(max_length=80)
    message    = models.TextField()
    page       = models.CharField(max_length=200, blank=True, help_text='The page the person came from, if known.')
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['is_resolved', '-created_at']

    def __str__(self):
        return f'{self.topic} — {self.name}'


# ── Child Model ──────────────────────────────────────────────
class Child(models.Model):
    user_id       = models.IntegerField(null=True, blank=True, db_index=True)
    first_name    = models.CharField(max_length=100)
    last_name     = models.CharField(max_length=100)
    date_of_birth = models.DateField()
    gender        = models.CharField(max_length=10)
    weight_kg     = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="Weight (kg)")
    height_cm     = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, verbose_name="Height (cm)")
    nutritional_status = models.CharField(max_length=50, blank=True, default='', verbose_name="Nutritional Status")
    barangay      = models.CharField(max_length=100, blank=True, default='')
    address       = models.CharField(max_length=255)

    def __str__(self):
        return f"{self.first_name} {self.last_name}"

    @property
    def age_years(self):
        """Current age in full completed years."""
        if not self.date_of_birth:
            return None
        today = timezone.localdate()
        return today.year - self.date_of_birth.year - (
            (today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day)
        )

    @property
    def age_months(self):
        """Age in total completed months."""
        if not self.date_of_birth:
            return None
        today = timezone.localdate()
        months = (today.year - self.date_of_birth.year) * 12 + (today.month - self.date_of_birth.month)
        if today.day < self.date_of_birth.day:
            months -= 1
        return max(0, months)

    @property
    def age_display(self):
        """Human-friendly age string (e.g. '3 yrs, 4 mos old' or '8 mos old')."""
        if not self.date_of_birth:
            return "Unknown"
        years = self.age_years
        months = self.age_months
        rem_months = months % 12
        if years == 0:
            return f"{months} mos old"
        elif rem_months == 0:
            return f"{years} yrs old"
        return f"{years} yrs, {rem_months} mos old"

    @property
    def has_active_flags(self):
        """Returns True only if the child has unresolved active flags."""
        return any(not f.is_resolved for f in self.flags.all())

    @property
    def active_flags_list(self):
        """Returns only unresolved active flags for this child."""
        return [f for f in self.flags.all() if not f.is_resolved]

    @property
    def active_flags_count(self):
        """Count of active unresolved flags."""
        return sum(1 for f in self.flags.all() if not f.is_resolved)


# ── Attendance Record Model ──────────────────────────────────
class Attendance(models.Model):
    child      = models.ForeignKey(Child, on_delete=models.CASCADE, related_name='attendances')
    date       = models.DateField(default=timezone.localdate)
    status     = models.CharField(max_length=10, choices=[('Present', 'Present'), ('Absent', 'Absent')], default='Present')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = "Attendance"
        verbose_name_plural = "Attendances"
        unique_together     = ('child', 'date')

    def __str__(self):
        return f"{self.child} - {self.date}: {self.status}"


# ── Flag / Alert Model ───────────────────────────────────────
class Flag(models.Model):
    FLAG_CHOICES = [
        ('Absence streak', 'Absence streak'),
        ('Underweight', 'Underweight'),
        ('Illness', 'Illness'),
        ('Behavioral', 'Behavioral'),
    ]
    child       = models.ForeignKey(Child, on_delete=models.CASCADE, related_name='flags')
    flag_type   = models.CharField(max_length=50, choices=FLAG_CHOICES, default='Absence streak')
    note        = models.TextField(blank=True)
    is_resolved = models.BooleanField(default=False)
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = "Flag"
        verbose_name_plural = "Flags"

    def __str__(self):
        return f"{self.flag_type} - {self.child}"


# ── About Me model ───────────────────────────────────────────
class AboutMe(models.Model):
    full_name    = models.CharField(max_length=150, verbose_name="Full Name")
    initials     = models.CharField(max_length=5, verbose_name="Avatar Initials",
                                    help_text="e.g. AZ — shown on the avatar circle")
    course       = models.CharField(max_length=150, verbose_name="Course",
                                    default="BS Information Technology")
    year_section = models.CharField(max_length=50, verbose_name="Year & Section",
                                    default="3rd Year — IT3A")
    role         = models.CharField(max_length=100, verbose_name="Role",
                                    default="Student Developer")
    bio          = models.TextField(verbose_name="About / Bio", blank=True)
    skills       = models.TextField(verbose_name="Skills (comma-separated)", blank=True,
                                    help_text="e.g. Python, Django, HTML & CSS, JavaScript")
    created_at   = models.DateTimeField(auto_now_add=True)
    updated_at   = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name        = "About Me"
        verbose_name_plural = "About Me"

    def __str__(self):
        return self.full_name

    def skills_list(self):
        return [s.strip() for s in self.skills.split(',') if s.strip()]


# ── MyModel (lab exercise) ───────────────────────────────────
class MyModel(models.Model):
    name         = models.CharField(max_length=100, verbose_name="Name")
    description  = models.TextField(verbose_name="Description", blank=True)
    age          = models.IntegerField(verbose_name="Age", default=0)
    email        = models.EmailField(verbose_name="Email", blank=True)
    phone_number = models.CharField(max_length=15, verbose_name="Phone Number", blank=True)
    created_at   = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = "My Model"
        verbose_name_plural = "My Models"

    def __str__(self):
        return self.name


# ── Test Model ───────────────────────────────────────────────
class TestModel(models.Model):
    title       = models.CharField(max_length=100, verbose_name="Title")
    number      = models.IntegerField(verbose_name="Number", default=0)
    is_active   = models.BooleanField(verbose_name="Is Active", default=True)
    notes       = models.TextField(verbose_name="Notes", blank=True)
    created_at  = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name        = "Test Model"
        verbose_name_plural = "Test Models"

    def __str__(self):
        return self.title


