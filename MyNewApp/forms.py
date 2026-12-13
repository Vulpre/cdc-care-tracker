import re
from django import forms
from django.utils import timezone
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from MyNewApp.models import Child, AboutMe, MyModel, Flag, FIELD_OFFICE_CHOICES


def validate_custom_username(username, exclude_user_id=None):
    """Validate and normalize a username across registration, admin, and profile forms."""
    username = (username or '').strip()
    if not re.match(r'^[\w.@+-]+$', username):
        raise ValidationError('Username can only contain letters, numbers, and @/./+/-/_ characters.')
    if len(username) < 3:
        raise ValidationError('Username must be at least 3 characters long.')
    if len(username) > 150:
        raise ValidationError('Username must be 150 characters or fewer.')
    qs = User.objects.using('default').filter(username__iexact=username)
    if exclude_user_id is not None:
        qs = qs.exclude(pk=exclude_user_id)
    if qs.exists():
        raise ValidationError('This username is already taken. Please choose another.')
    return username


def validate_custom_email(email, exclude_user_id=None):
    """Normalize and check case-insensitive email uniqueness."""
    email = (email or '').strip().lower()
    qs = User.objects.using('default').filter(email__iexact=email)
    if exclude_user_id is not None:
        qs = qs.exclude(pk=exclude_user_id)
    if qs.exists():
        raise ValidationError('An account with this email address already exists.')
    return email


def validate_name_part(value, field_label):
    """Trim and enforce minimum length for first/last names."""
    value = (value or '').strip()
    if len(value) < 2:
        raise ValidationError(f'{field_label} must be at least 2 characters.')
    return value


class RegistrationForm(forms.Form):
    field_office = forms.ChoiceField(
        choices=FIELD_OFFICE_CHOICES,
        required=True,
        widget=forms.Select(attrs={
            'class': 'input',
        }),
        label='Field Office',
    )
    first_name = forms.CharField(
        max_length=50,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'input',
            'placeholder': 'First Name',
            'autocomplete': 'given-name',
            'autofocus': 'autofocus'
        })
    )
    last_name = forms.CharField(
        max_length=50,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'input',
            'placeholder': 'Last Name',
            'autocomplete': 'family-name'
        })
    )
    username = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'input',
            'placeholder': 'Choose a username',
            'autocomplete': 'username'
        })
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'input',
            'placeholder': 'name@example.com',
            'autocomplete': 'email'
        })
    )
    password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'class': 'input',
            'placeholder': 'Create a password',
            'autocomplete': 'new-password'
        })
    )
    confirm_password = forms.CharField(
        required=True,
        widget=forms.PasswordInput(attrs={
            'class': 'input',
            'placeholder': 'Re-enter password',
            'autocomplete': 'new-password'
        })
    )

    def clean_first_name(self):
        return validate_name_part(self.cleaned_data.get('first_name', ''), 'First name')

    def clean_last_name(self):
        return validate_name_part(self.cleaned_data.get('last_name', ''), 'Last name')

    def clean_username(self):
        return validate_custom_username(self.cleaned_data.get('username', ''))

    def clean_email(self):
        return validate_custom_email(self.cleaned_data.get('email', ''))

    def clean(self):
        cleaned_data = super().clean()
        password = cleaned_data.get('password')
        confirm_password = cleaned_data.get('confirm_password')

        if password and confirm_password:
            if password != confirm_password:
                self.add_error('confirm_password', 'Passwords do not match.')
            else:
                username = cleaned_data.get('username', '')
                user = User(username=username, email=cleaned_data.get('email', ''))
                try:
                    validate_password(password, user=user)
                except ValidationError as e:
                    self.add_error('password', e)

        return cleaned_data

    def save(self):
        cleaned_data = self.cleaned_data
        user = User.objects.create_user(
            username=cleaned_data['username'],
            email=cleaned_data['email'],
            password=cleaned_data['password'],
            first_name=cleaned_data['first_name'],
            last_name=cleaned_data['last_name'],
            is_staff=False,
            is_superuser=False,
            is_active=False,  # activated after the emailed code is verified (see otp.py)
        )
        # Create the UserProfile with the chosen field office
        from MyNewApp.models import UserProfile
        UserProfile.objects.create(
            user=user,
            field_office=cleaned_data['field_office'],
        )
        return user


class ChildForm(forms.ModelForm):
    class Meta:
        model = Child
        fields = [
            'first_name', 'last_name', 'date_of_birth', 'gender',
            'weight_kg', 'height_cm', 'barangay', 'address'
        ]
        widgets = {
            'date_of_birth': forms.DateInput(attrs={
                'type': 'date',
                'class': 'input',
                'id': 'dob_input',
            }),
            'weight_kg': forms.NumberInput(attrs={'class': 'input', 'placeholder': 'e.g. 14.5', 'step': '0.1', 'min': '1'}),
            'height_cm': forms.NumberInput(attrs={'class': 'input', 'placeholder': 'e.g. 95.0', 'step': '0.1', 'min': '30'}),
        }

    def clean_date_of_birth(self):
        dob = self.cleaned_data.get('date_of_birth')
        if dob:
            today = timezone.localdate()
            if dob > today:
                raise forms.ValidationError("Date of birth cannot be in the future.")
            # Calculate age in years
            age_years = today.year - dob.year - (
                (today.month, today.day) < (dob.month, dob.day)
            )
            if age_years > 12:
                raise forms.ValidationError("Child must be 12 years old or younger for CDC enrollment.")
        return dob


class FlagForm(forms.ModelForm):
    class Meta:
        model = Flag
        fields = ['child', 'flag_type', 'note']
        widgets = {
            'child': forms.Select(attrs={'class': 'input'}),
            'flag_type': forms.Select(attrs={'class': 'input'}),
            'note': forms.Textarea(attrs={'class': 'textarea', 'placeholder': 'What did you notice?'}),
        }

class AboutMeForm(forms.ModelForm):
    class Meta:
        model = AboutMe
        fields = ['full_name', 'initials', 'course', 'year_section', 'role', 'bio', 'skills']

class MyModelForm(forms.ModelForm):
    class Meta:
        model = MyModel
        fields = '__all__'


class AdminCreateUserForm(forms.Form):
    ROLE_CHOICES = [
        ('worker', 'Day Care Worker'),
        ('staff', 'Staff Admin'),
        ('superuser', 'System Superuser'),
    ]

    field_office = forms.ChoiceField(choices=FIELD_OFFICE_CHOICES, required=True)
    role = forms.ChoiceField(choices=ROLE_CHOICES, required=True, initial='worker')
    first_name = forms.CharField(max_length=50, required=True)
    last_name = forms.CharField(max_length=50, required=True)
    username = forms.CharField(max_length=150, required=True)
    email = forms.EmailField(required=True)
    password = forms.CharField(required=True, widget=forms.PasswordInput)
    is_active = forms.BooleanField(required=False, initial=True)

    def clean_username(self):
        return validate_custom_username(self.cleaned_data.get('username', ''))

    def clean_email(self):
        return validate_custom_email(self.cleaned_data.get('email', ''))

    def clean_password(self):
        password = self.cleaned_data.get('password', '')
        user = User(
            username=self.cleaned_data.get('username', ''),
            email=self.cleaned_data.get('email', ''),
        )
        validate_password(password, user=user)
        return password

    def save(self):
        from MyNewApp.models import UserProfile

        data = self.cleaned_data
        role = data['role']
        user = User.objects.create_user(
            username=data['username'],
            email=data['email'],
            password=data['password'],
            first_name=data['first_name'].strip(),
            last_name=data['last_name'].strip(),
            is_staff=(role in ('staff', 'superuser')),
            is_superuser=(role == 'superuser'),
            is_active=bool(data.get('is_active', True)),
        )
        UserProfile.objects.create(
            user=user,
            field_office=data['field_office'],
        )
        return user


class ProfileUpdateForm(forms.Form):
    """Allows an authenticated user to customize their name, username, and email."""
    first_name = forms.CharField(
        max_length=50,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'input',
            'placeholder': 'First Name',
            'autocomplete': 'given-name',
        }),
        label='First Name',
    )
    last_name = forms.CharField(
        max_length=50,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'input',
            'placeholder': 'Last Name',
            'autocomplete': 'family-name',
        }),
        label='Last Name',
    )
    username = forms.CharField(
        max_length=150,
        required=True,
        widget=forms.TextInput(attrs={
            'class': 'input',
            'placeholder': 'Enter a username',
            'autocomplete': 'username',
            'autocapitalize': 'none',
            'spellcheck': 'false',
        }),
        label='Username',
    )
    email = forms.EmailField(
        required=True,
        widget=forms.EmailInput(attrs={
            'class': 'input',
            'placeholder': 'name@example.com',
            'autocomplete': 'email',
        }),
        label='Email Address',
    )

    def __init__(self, *args, user=None, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if user is not None and not self.is_bound:
            self.initial.update({
                'first_name': user.first_name,
                'last_name': user.last_name,
                'username': user.username,
                'email': user.email,
            })

    def clean_first_name(self):
        return validate_name_part(self.cleaned_data.get('first_name', ''), 'First name')

    def clean_last_name(self):
        return validate_name_part(self.cleaned_data.get('last_name', ''), 'Last name')

    def clean_username(self):
        exclude_id = self.user.pk if self.user is not None else None
        return validate_custom_username(self.cleaned_data.get('username', ''), exclude_user_id=exclude_id)

    def clean_email(self):
        exclude_id = self.user.pk if self.user is not None else None
        return validate_custom_email(self.cleaned_data.get('email', ''), exclude_user_id=exclude_id)

    def save(self):
        self.user.first_name = self.cleaned_data['first_name']
        self.user.last_name = self.cleaned_data['last_name']
        self.user.username = self.cleaned_data['username']
        self.user.email = self.cleaned_data['email']
        self.user.save(
            using='default',
            update_fields=['first_name', 'last_name', 'username', 'email'],
        )
        return self.user


class SupportForm(forms.Form):
    """Help Center "Contact support" form. Name and email are filled in for logged-in users."""
    TOPICS = [
        ('Account or logging in', 'My account or logging in'),
        ('Attendance', 'Daily attendance'),
        ("Children's records", "Children's records"),
        ('Flags', 'Flags and follow-ups'),
        ('Reports', 'Monthly reports'),
        ('Something else', 'Something else'),
    ]
    name    = forms.CharField(max_length=150, error_messages={'required': 'Enter your name.'})
    email   = forms.EmailField(error_messages={'required': 'Enter your email so we can reply.',
                                               'invalid': 'Enter an email like name@example.com.'})
    topic   = forms.ChoiceField(choices=TOPICS, error_messages={'required': 'Choose a topic.'})
    message = forms.CharField(min_length=10, max_length=3000,
                              error_messages={'required': 'Tell us what you need help with.',
                                              'min_length': 'Add a little more detail (at least 10 characters).'})
    website = forms.CharField(required=False)  # honeypot: hidden from people, bots fill it in
