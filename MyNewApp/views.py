from datetime import date, datetime, timedelta
import calendar
from django.shortcuts import render, redirect, get_object_or_404
from django.urls import reverse
from django.http import HttpResponse, HttpResponseForbidden, JsonResponse
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.tokens import default_token_generator
from django.contrib.auth.models import User
from django.contrib import messages
from django.utils import timezone
from django.db import DatabaseError, IntegrityError, OperationalError, ProgrammingError
from django.db.models import Q
from MyNewApp.models import Child, AboutMe, Attendance, Flag, EmailVerification, UserProfile, FIELD_OFFICE_CHOICES, FIELD_OFFICE_DB_MAP, SupportRequest
from MyNewApp.forms import ChildForm, RegistrationForm, AdminCreateUserForm, ProfileUpdateForm, SupportForm
from MyNewApp.ml.predictor import predict_nutritional_status
from MyNewApp import otp, approval, help_center
from MyNewApp.db_router import (
    set_db_alias,
    get_office_definitions,
    scope_to_db_alias,
    get_configured_office_dbs,
)
from MyNewApp.reports import (
    get_monthly_attendance_data,
    generate_attendance_excel,
    generate_attendance_pdf
)


def _is_system_admin(request):
    return bool(getattr(request, 'user', None) and request.user.is_authenticated and request.user.is_superuser)


def _get_admin_scope(request):
    scope = request.session.get('admin_office_scope', 'all') if hasattr(request, 'session') else 'all'
    valid_scopes = {'all', 'default'} | set(FIELD_OFFICE_DB_MAP.keys())
    return scope if scope in valid_scopes else 'all'


def _get_scope_db_aliases(request):
    """Returns list of DB aliases active for this request."""
    if _is_system_admin(request):
        scope = _get_admin_scope(request)
        mapped = scope_to_db_alias(scope)
        if mapped is not None:
            return [mapped]
        return get_configured_office_dbs()
    try:
        return [request.user.profile.db_alias]
    except Exception:
        return ['default']


def _resolve_target_db(request):
    """Resolves a single target DB alias for detail/edit/delete/flag actions."""
    if _is_system_admin(request):
        db_param = (request.GET.get('db') or request.POST.get('db_alias') or '').strip()
        configured = set(get_configured_office_dbs())
        if db_param in configured:
            return db_param
        mapped = scope_to_db_alias(_get_admin_scope(request))
        if mapped in configured:
            return mapped
        return 'default'
    return _get_scope_db_aliases(request)[0]


def _office_meta_by_db():
    return {
        db_alias: (scope_key, label, short_label)
        for scope_key, db_alias, label, short_label in get_office_definitions()
    }


def _safe_db_call(alias, fn, fallback=None):
    """Runs fn(alias), gracefully skipping secondary office DBs if unconfigured/blocked in isolated unit tests."""
    from django.test.testcases import DatabaseOperationForbidden
    try:
        return fn(alias)
    except DatabaseOperationForbidden:
        if alias == 'default':
            raise
        return fallback
    except (DatabaseError, OperationalError, ProgrammingError):
        if alias == 'default':
            raise
        return fallback


def _annotate_records(records, db_alias, office_meta, user_names=None):
    scope_key, office_label, office_short = office_meta.get(
        db_alias, ('default', 'General / Default Office', 'Default')
    )
    for rec in records:
        rec.db_alias = db_alias
        rec.office_scope = scope_key
        rec.office_label = office_label
        rec.office_short = office_short
        uid = getattr(rec, 'user_id', None)
        if uid is None and hasattr(rec, 'child'):
            uid = getattr(rec.child, 'user_id', None)
        if user_names is not None:
            rec.worker_name = user_names.get(uid, f'User #{uid}' if uid else 'Unassigned')


def _get_user_names_map():
    return {
        u.id: (u.get_full_name() or u.username)
        for u in User.objects.using('default').only('id', 'username', 'first_name', 'last_name')
    }


def _apply_field_office_db(request):
    """Set the thread-local DB alias from the logged-in user's field office or admin scope."""
    if request.user.is_authenticated:
        if request.user.is_superuser:
            mapped = scope_to_db_alias(_get_admin_scope(request))
            set_db_alias(mapped or 'default')
        else:
            try:
                set_db_alias(request.user.profile.db_alias)
            except Exception:
                set_db_alias('default')


# ── LANDING ──────────────────────────────────────────────────

def landing(request):
    """Public landing page at '/'. Signed-in users see a 'Go to dashboard' button instead of log in."""
    from MyNewApp.models import FIELD_OFFICE_CHOICES
    # "Field Office 1 — Ayala District" -> "Ayala"
    districts = [label.split('—')[-1].replace('District', '').strip() for _, label in FIELD_OFFICE_CHOICES]
    return render(request, 'landing.html', {'districts': districts})


# ── HELP CENTER ──────────────────────────────────────────────

SUPPORT_COOLDOWN_SECONDS = 60


def help_view(request):
    """Help Center: searchable FAQs plus a Contact support form. Open to everyone."""
    page = (request.GET.get('from') or request.POST.get('page') or '')[:60]
    user = request.user if request.user.is_authenticated else None
    initial = {'name': user.get_full_name() or user.username, 'email': user.email} if user else {}

    form = SupportForm(request.POST or None, initial=initial)
    if request.method == 'POST':
        last = request.session.get('support_sent_at', 0)
        now = timezone.now().timestamp()
        if form.is_valid() and form.cleaned_data['website']:
            return redirect(f"{reverse('help')}?sent=1#contact")  # honeypot tripped: pretend it worked
        if form.is_valid() and now - last < SUPPORT_COOLDOWN_SECONDS:
            form.add_error(None, 'You just sent a message. Please wait a minute before sending another.')
        elif form.is_valid():
            d = form.cleaned_data
            support = SupportRequest.objects.create(
                user=user, name=d['name'], email=d['email'], topic=d['topic'],
                message=d['message'], page=page)
            help_center.notify_admins(request, support)
            request.session['support_sent_at'] = now
            return redirect(f"{reverse('help')}?sent=1#contact")

    categories = help_center.load_categories()
    topic = help_center.topic_for(page, categories)
    shown = {f.pk for f in topic.items[:4]} if topic else set()  # don't repeat the "for this page" list
    return render(request, 'help.html', {
        'base_template': 'base.html' if user else 'auth_base.html',
        'categories': categories,
        'popular': [f for c in categories for f in c.items if f.is_popular and f.pk not in shown][:5],
        'topic': topic,
        'page': page,
        'form': form,
        'sent': request.GET.get('sent') == '1',
        'query': request.GET.get('q', '')[:100],
    })


# ── LOGIN / LOGOUT / PASSWORD RESET ──────────────────────────

def index(request):
    """Login page. Redirect to dashboard if already logged in."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    error = None
    username = ''

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        if not username:
            error = 'Please enter your username or email.'
        elif not password:
            error = 'Please enter your password.'
        else:
            # Allow logging in with either username or email
            login_username = username
            if '@' in username:
                matched_user = User.objects.filter(email__iexact=username).first()
                if matched_user:
                    login_username = matched_user.username
            else:
                matched_user = User.objects.filter(username__iexact=username).first()
                if matched_user:
                    login_username = matched_user.username

            user = authenticate(request, username=login_username, password=password)
            if user is not None:
                login(request, user)
                # Honour ?next= param if present
                next_url = request.GET.get('next', '/dashboard/')
                return redirect(next_url)
            elif _is_unverified(matched_user) and matched_user.check_password(password):
                # Signed up but never entered the emailed code: send a fresh one.
                if otp.seconds_until_resend(matched_user) == 0:
                    otp.send_code(matched_user)
                request.session[VERIFY_SESSION_KEY] = matched_user.pk
                return redirect('verify_email')
            elif approval.is_awaiting_approval(matched_user) and matched_user.check_password(password):
                # Only after the right password, so this doesn't reveal which accounts exist.
                error = "Your account is waiting for an administrator's approval. We'll email you once it's approved."
            else:
                error = 'Incorrect username or password. Please try again.'

    return render(request, 'index.html', {'error': error, 'username': username})


def register_view(request):
    """Sign up / Create account view. Registers a new teacher/staff user."""
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        form = RegistrationForm(request.POST)
        if form.is_valid():
            # Account starts inactive until the emailed code is entered.
            user = form.save()
            otp.send_code(user)
            request.session[VERIFY_SESSION_KEY] = user.pk
            return redirect('verify_email')
    else:
        form = RegistrationForm()

    return render(request, 'register.html', {'form': form})


# ── EMAIL VERIFICATION (OTP) ─────────────────────────────────

VERIFY_SESSION_KEY = 'verify_user_id'


def _is_unverified(user):
    """Inactive *and* has a pending code. Admin-disabled accounts have no code row."""
    return (user is not None and not user.is_active
            and EmailVerification.objects.filter(user=user).exists())


def _pending_user(request):
    user = User.objects.filter(pk=request.session.get(VERIFY_SESSION_KEY)).first()
    return user if _is_unverified(user) else None


def verify_email(request):
    """Enter the 6-digit code sent after sign-up."""
    user = _pending_user(request)
    if user is None:
        request.session.pop(VERIFY_SESSION_KEY, None)
        return redirect('index')

    error = None
    if request.method == 'POST':
        code = ''.join(ch for ch in request.POST.get('code', '') if ch.isdigit())
        if len(code) != 6:
            error = 'Enter the 6-digit code from the email.'
        else:
            result = otp.check_code(user, code)
            if result == otp.OK:
                request.session.pop(VERIFY_SESSION_KEY, None)
                approval.notify_admins(request, user)
                request.session[PENDING_SESSION_KEY] = user.first_name or user.username
                return redirect('account_pending')
            error = {
                otp.WRONG:    "That code isn't right. Check the email and try again.",
                otp.EXPIRED:  'That code has expired. Send a new code below.',
                otp.TOO_MANY: 'Too many wrong tries. Send a new code below.',
                otp.MISSING:  'Send a new code below.',
            }[result]

    return render(request, 'verify-email.html', {
        'error': error,
        'masked_email': otp.mask_email(user.email),
        'resend_in': otp.seconds_until_resend(user),
        'ttl_minutes': int(otp.CODE_TTL.total_seconds() // 60),
    })


PENDING_SESSION_KEY = 'pending_approval_name'


def account_pending(request):
    """Shown once after the email is verified: the account now needs an admin's approval."""
    name = request.session.pop(PENDING_SESSION_KEY, None)
    if name is None:
        return redirect('index')
    return render(request, 'account-pending.html', {'name': name})


def resend_verification(request):
    """POST only: email a new code, at most once per cooldown."""
    user = _pending_user(request)
    if user is None:
        return redirect('index')
    if request.method == 'POST':
        if otp.seconds_until_resend(user) == 0:
            otp.send_code(user)
            messages.success(request, 'A new code is on its way.')
    return redirect('verify_email')


def cancel_verification(request):
    """POST only: discard the unverified sign-up so the person can register again."""
    user = _pending_user(request)
    if user is not None and request.method == 'POST':
        user.delete()  # cascades to UserProfile and EmailVerification
        request.session.pop(VERIFY_SESSION_KEY, None)
        return redirect('register')
    return redirect('verify_email' if user else 'index')


def logout_view(request):
    """Log the user out and redirect to the login page."""
    logout(request)
    return redirect('index')


def password_reset_request(request):
    """Send a password-reset e-mail (prints to console in dev)."""
    sent = False
    if request.method == 'POST':
        form = PasswordResetForm(request.POST)
        if form.is_valid():
            form.save(
                request=request,
                use_https=request.is_secure(),
                token_generator=default_token_generator,
                email_template_name='registration/password_reset_email.html',
            )
            sent = True
    else:
        form = PasswordResetForm()
    return render(request, 'password-reset.html', {'form': form, 'sent': sent})


def _load_scoped_children(request, query='', order_by=('last_name', 'first_name')):
    """Loads children across active DB aliases, scoped by user_id unless superuser."""
    is_admin = _is_system_admin(request)
    aliases = _get_scope_db_aliases(request)
    office_meta = _office_meta_by_db()
    user_names = _get_user_names_map() if is_admin else None
    children = []

    def _fetch(alias):
        qs = Child.objects.using(alias)
        if not is_admin:
            qs = qs.filter(user_id=request.user.id)
        if query:
            qs = qs.filter(
                Q(first_name__icontains=query)
                | Q(last_name__icontains=query)
                | Q(barangay__icontains=query)
                | Q(address__icontains=query)
            )
        rows = list(qs.prefetch_related('flags').order_by(*order_by))
        _annotate_records(rows, alias, office_meta, user_names)
        return rows

    for alias in aliases:
        rows = _safe_db_call(alias, _fetch, fallback=[])
        if rows:
            children.extend(rows)

    if order_by == ('-id',):
        children.sort(key=lambda c: c.id, reverse=True)
    else:
        children.sort(key=lambda c: ((c.last_name or '').lower(), (c.first_name or '').lower()))
    return children


def _count_unresolved_flags(request):
    is_admin = _is_system_admin(request)
    total = 0
    for alias in _get_scope_db_aliases(request):
        def _count(a):
            qs = Flag.objects.using(a).filter(is_resolved=False)
            if not is_admin:
                qs = qs.filter(child__user_id=request.user.id)
            return qs.count()
        total += _safe_db_call(alias, _count, fallback=0)
    return total


def _child_detail_redirect(child_id, db_alias, is_admin):
    from django.urls import reverse
    url = reverse('view_child', args=[child_id])
    if is_admin and db_alias:
        return redirect(f'{url}?db={db_alias}')
    return redirect(url)


# ── ALL VIEWS BELOW REQUIRE LOGIN ─────────────────────────────

@login_required
def select_cdc(request):
    return render(request, 'select-cdc.html')


@login_required
def set_admin_scope(request):
    """Switch active Field Office scope in session (superuser only)."""
    if not _is_system_admin(request):
        return HttpResponseForbidden('Administrator access required.')
    scope = (request.POST.get('scope') or request.GET.get('scope') or 'all').strip()
    valid_scopes = {'all', 'default'} | set(FIELD_OFFICE_DB_MAP.keys())
    request.session['admin_office_scope'] = scope if scope in valid_scopes else 'all'

    next_url = (request.POST.get('next') or request.GET.get('next') or '').strip()
    if next_url.startswith('/'):
        return redirect(next_url)
    referer = request.META.get('HTTP_REFERER', '')
    if referer and ('http://' in referer or 'https://' in referer):
        return redirect(referer)
    return redirect('dashboard')


@login_required
def dashboard(request):
    _apply_field_office_db(request)
    today = timezone.localdate()
    is_admin = _is_system_admin(request)
    aliases = _get_scope_db_aliases(request)
    office_meta = _office_meta_by_db()
    user_names = _get_user_names_map() if is_admin else None

    total_children = 0
    present_today = 0
    absent_today = 0
    unresolved_flags = 0
    all_children = []
    recent_flags = []
    recent_attendance = []

    day_list = [today - timedelta(days=i) for i in range(6, -1, -1)]
    chart_labels = [d.strftime('%b %d') for d in day_list]
    chart_present_map = {d: 0 for d in day_list}
    chart_absent_map = {d: 0 for d in day_list}

    for alias in aliases:
        def _collect(a):
            c_qs = Child.objects.using(a)
            a_qs = Attendance.objects.using(a)
            f_qs = Flag.objects.using(a)
            if not is_admin:
                c_qs = c_qs.filter(user_id=request.user.id)
                a_qs = a_qs.filter(child__user_id=request.user.id)
                f_qs = f_qs.filter(child__user_id=request.user.id)

            c_cnt = c_qs.count()
            p_cnt = a_qs.filter(date=today, status='Present').count()
            ab_cnt = a_qs.filter(date=today, status='Absent').count()
            uf_cnt = f_qs.filter(is_resolved=False).count()

            c_rows = list(c_qs.prefetch_related('flags').order_by('-id')[:5])
            _annotate_records(c_rows, a, office_meta, user_names)

            f_rows = list(f_qs.filter(is_resolved=False).select_related('child').order_by('-created_at')[:5])
            _annotate_records(f_rows, a, office_meta, user_names)

            att_rows = list(a_qs.select_related('child').order_by('-created_at')[:5])
            _annotate_records(att_rows, a, office_meta, user_names)

            week_atts = list(a_qs.filter(date__in=day_list).values_list('date', 'status'))
            return (c_cnt, p_cnt, ab_cnt, uf_cnt, c_rows, f_rows, att_rows, week_atts)

        res = _safe_db_call(alias, _collect)
        if not res:
            continue
        c_cnt, p_cnt, ab_cnt, uf_cnt, c_rows, f_rows, att_rows, week_atts = res
        total_children += c_cnt
        present_today += p_cnt
        absent_today += ab_cnt
        unresolved_flags += uf_cnt
        all_children.extend(c_rows)
        recent_flags.extend(f_rows)
        recent_attendance.extend(att_rows)
        for d, st in week_atts:
            if st == 'Present' and d in chart_present_map:
                chart_present_map[d] += 1
            elif st == 'Absent' and d in chart_absent_map:
                chart_absent_map[d] += 1

    all_children.sort(key=lambda c: c.id, reverse=True)
    recent_flags.sort(key=lambda f: f.created_at, reverse=True)
    recent_attendance.sort(key=lambda a: a.created_at, reverse=True)

    chart_present = [chart_present_map[d] for d in day_list]
    chart_absent = [chart_absent_map[d] for d in day_list]

    field_office_label = ''
    if is_admin:
        scope = _get_admin_scope(request)
        if scope == 'all':
            field_office_label = 'System Administrator · All Field Offices'
        elif scope == 'default':
            field_office_label = 'System Administrator · General / Default Office'
        else:
            field_office_label = f"System Administrator · {dict(FIELD_OFFICE_CHOICES).get(scope, scope)}"
    else:
        try:
            field_office_label = request.user.profile.get_field_office_display()
        except Exception:
            pass

    admin_stats = None
    if is_admin:
        office_breakdown = []
        for scope_key, db_alias, label, short_label in get_office_definitions():
            def _office_counts(a):
                return (
                    Child.objects.using(a).count(),
                    Flag.objects.using(a).filter(is_resolved=False).count(),
                )
            counts = _safe_db_call(db_alias, _office_counts, fallback=(0, 0))
            office_breakdown.append({
                'scope_key': scope_key,
                'db_alias': db_alias,
                'label': label,
                'short_label': short_label,
                'children_count': counts[0],
                'active_flags': counts[1],
            })
        admin_stats = {
            'total_users': User.objects.using('default').count(),
            'active_users': User.objects.using('default').filter(is_active=True).count(),
            'pending_verifications': EmailVerification.objects.using('default').count(),
            'pending_approvals': User.objects.using('default').filter(
                is_active=False,
                email_verification__isnull=True,
            ).count(),
            'office_breakdown': office_breakdown,
        }

    return render(request, 'dashboard.html', {
        'today':             today,
        'total_children':    total_children,
        'present_today':     present_today,
        'absent_today':      absent_today,
        'marked_today':      present_today + absent_today,
        'left_to_mark':      max(total_children - present_today - absent_today, 0),
        'unresolved_flags':  unresolved_flags,
        'children':          all_children[:5],
        'recent_flags':      recent_flags[:5],
        'recent_attendance': recent_attendance[:5],
        'chart_labels':      chart_labels,
        'chart_present':     chart_present,
        'chart_absent':      chart_absent,
        'field_office_label': field_office_label,
        'admin_stats':       admin_stats,
    })

@login_required
def attendance(request):
    _apply_field_office_db(request)
    is_admin = _is_system_admin(request)
    children = _load_scoped_children(request)
    unresolved_flags = _count_unresolved_flags(request)
    today = timezone.localdate()

    # Parse and validate target date from POST or GET
    if request.method == 'POST':
        date_str = request.POST.get('target_date', '').strip() or request.GET.get('date', '').strip()
    else:
        date_str = request.GET.get('date', '').strip()

    if date_str:
        try:
            target_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            messages.error(request, 'Invalid date format. Showing today instead.')
            target_date = today
    else:
        target_date = today

    # Prevent future dates
    if target_date > today:
        messages.warning(request, f'Attendance cannot be recorded for future dates. Displaying today ({today.strftime("%b %d, %Y")}).')
        return redirect(f'/attendance/?date={today.strftime("%Y-%m-%d")}')

    is_today = (target_date == today)
    is_past = (target_date < today)
    prev_date = target_date - timedelta(days=1)
    next_date = (target_date + timedelta(days=1)) if target_date < today else None

    if request.method == 'POST':
        present_count = 0
        absent_count = 0
        for child in children:
            row_key = f'{child.db_alias}__{child.id}' if is_admin else str(child.id)
            status = request.POST.get(f'status_{row_key}') or request.POST.get(f'status_{child.id}', 'Present')
            Attendance.objects.using(child.db_alias).update_or_create(
                child=child,
                date=target_date,
                defaults={'status': status}
            )
            if status == 'Present':
                present_count += 1
            else:
                absent_count += 1

        request.session['att_date'] = target_date.strftime('%Y-%m-%d')
        request.session['att_present'] = present_count
        request.session['att_absent'] = absent_count
        return redirect('attendance_saved')

    # GET: Check existing records for target_date across active DBs
    att_map = {}
    has_existing = False
    by_alias = {}
    for c in children:
        by_alias.setdefault(c.db_alias, []).append(c.id)

    for alias, c_ids in by_alias.items():
        def _fetch_att(a):
            return list(Attendance.objects.using(a).filter(child_id__in=c_ids, date=target_date))
        recs = _safe_db_call(alias, _fetch_att, fallback=[])
        if recs:
            has_existing = True
            for rec in recs:
                att_map[(alias, rec.child_id)] = rec.status

    child_statuses = []
    present_tally = 0
    absent_tally = 0
    for child in children:
        st = att_map.get((child.db_alias, child.id), 'Present')
        if st == 'Present':
            present_tally += 1
        else:
            absent_tally += 1
        row_key = f'{child.db_alias}__{child.id}' if is_admin else str(child.id)
        child_statuses.append({
            'child': child,
            'status': st,
            'row_key': row_key,
        })

    return render(request, 'attendance.html', {
        'children': children,
        'child_statuses': child_statuses,
        'target_date': target_date,
        'today': today,
        'is_today': is_today,
        'is_past': is_past,
        'prev_date': prev_date,
        'next_date': next_date,
        'has_existing': has_existing,
        'present_tally': present_tally,
        'absent_tally': absent_tally,
        'unresolved_flags': unresolved_flags,
    })

@login_required
def attendance_saved(request):
    present = request.session.get('att_present', 0)
    absent  = request.session.get('att_absent', 0)
    date_str = request.session.get('att_date')
    saved_date = None
    if date_str:
        try:
            saved_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        except ValueError:
            pass
    return render(request, 'attendance-saved.html', {
        'present': present,
        'absent': absent,
        'saved_date': saved_date,
    })

# ── FULL CRUD: CHILD ──────────────────────────────────────────

@login_required
def child_record(request):
    _apply_field_office_db(request)
    is_admin = _is_system_admin(request)
    children = _load_scoped_children(request)
    unresolved_flags = _count_unresolved_flags(request)
    form = ChildForm(request.POST or None)

    office_choices = [(k, lbl) for k, _, lbl, _ in get_office_definitions()]
    default_scope = _get_admin_scope(request) if is_admin else 'default'
    if default_scope == 'all':
        default_scope = 'default'
    assignable_users = User.objects.using('default').filter(is_active=True).order_by('username') if is_admin else []

    if request.method == 'POST' and form.is_valid():
        child = form.save(commit=False)
        if is_admin:
            target_scope = request.POST.get('target_office', default_scope).strip()
            target_db = scope_to_db_alias(target_scope) or 'default'
            assigned_uid = request.POST.get('assigned_user_id', '').strip()
            if assigned_uid.isdigit() and User.objects.using('default').filter(id=int(assigned_uid)).exists():
                child.user_id = int(assigned_uid)
            else:
                child.user_id = request.user.id
        else:
            target_db = _get_scope_db_aliases(request)[0]
            child.user_id = request.user.id

        set_db_alias(target_db)

        # Machine Learning: Nutritional Status Prediction based on WHO Standards
        if child.weight_kg and child.height_cm:
            ml_res = predict_nutritional_status(
                date_of_birth=child.date_of_birth,
                gender_str=child.gender,
                weight_kg=child.weight_kg,
                height_cm=child.height_cm
            )
            child.nutritional_status = ml_res['status']
            child.save(using=target_db)

            # Automatic Flag creation if child is underweight or at risk
            if ml_res.get('flag_type'):
                Flag.objects.using(target_db).create(
                    child=child,
                    flag_type=ml_res['flag_type'],
                    note=f"[ML Assessment] Predicted as {ml_res['status']} (BMI: {ml_res['bmi']}). {ml_res['recommendation']}"
                )
                messages.warning(
                    request,
                    f"Child saved! ML Assessment: {ml_res['status']} (BMI: {ml_res['bmi']}). Flag created for dietary intervention."
                )
            else:
                messages.success(
                    request,
                    f"Child saved! ML Assessment: {ml_res['status']} (BMI: {ml_res['bmi']}). Normal growth detected."
                )
        else:
            child.save(using=target_db)
            messages.success(request, 'Child record saved successfully.')

        return redirect('child_record')

    return render(request, 'child-record.html', {
        'children': children,
        'form': form,
        'unresolved_flags': unresolved_flags,
        'office_choices': office_choices,
        'selected_office': default_scope,
        'assignable_users': assignable_users,
    })

@login_required
def view_child(request, id):
    is_admin = _is_system_admin(request)
    target_db = _resolve_target_db(request)
    set_db_alias(target_db)

    qs = Child.objects.using(target_db)
    if is_admin:
        child = get_object_or_404(qs, id=id)
    else:
        child = get_object_or_404(qs, id=id, user_id=request.user.id)

    office_meta = _office_meta_by_db()
    user_names = _get_user_names_map() if is_admin else None
    _annotate_records([child], target_db, office_meta, user_names)

    attendances = Attendance.objects.using(target_db).filter(child=child).order_by('-date')[:5]
    flags = Flag.objects.using(target_db).filter(child=child).order_by('-created_at')
    active_flags = Flag.objects.using(target_db).filter(child=child, is_resolved=False).order_by('-created_at')
    resolved_flags = Flag.objects.using(target_db).filter(child=child, is_resolved=True).order_by('-created_at')
    unresolved_flags = _count_unresolved_flags(request)
    return render(request, 'record-detail.html', {
        'child': child,
        'db_alias': target_db,
        'attendances': attendances,
        'flags': flags,
        'active_flags': active_flags,
        'resolved_flags': resolved_flags,
        'has_active_flags': active_flags.exists(),
        'unresolved_flags': unresolved_flags,
    })

@login_required
def edit_child(request, id):
    is_admin = _is_system_admin(request)
    target_db = _resolve_target_db(request)
    set_db_alias(target_db)

    qs = Child.objects.using(target_db)
    if is_admin:
        child = get_object_or_404(qs, id=id)
    else:
        child = get_object_or_404(qs, id=id, user_id=request.user.id)

    form = ChildForm(request.POST or None, instance=child)
    if request.method == 'POST' and form.is_valid():
        updated_child = form.save(commit=False)
        if updated_child.weight_kg and updated_child.height_cm:
            ml_res = predict_nutritional_status(
                date_of_birth=updated_child.date_of_birth,
                gender_str=updated_child.gender,
                weight_kg=updated_child.weight_kg,
                height_cm=updated_child.height_cm
            )
            updated_child.nutritional_status = ml_res['status']
            if ml_res.get('flag_type') and not Flag.objects.using(target_db).filter(
                child=updated_child, flag_type=ml_res['flag_type'], is_resolved=False
            ).exists():
                Flag.objects.using(target_db).create(
                    child=updated_child,
                    flag_type=ml_res['flag_type'],
                    note=f"[ML Assessment] {ml_res['status']} (BMI: {ml_res['bmi']}). {ml_res['recommendation']}"
                )
        updated_child.save(using=target_db)
        messages.success(request, 'Child record updated successfully.')
        return _child_detail_redirect(child.id, target_db, is_admin)
    return render(request, 'edit-child.html', {'child': child, 'form': form, 'db_alias': target_db})

@login_required
def delete_child(request, id):
    is_admin = _is_system_admin(request)
    target_db = _resolve_target_db(request)
    set_db_alias(target_db)

    qs = Child.objects.using(target_db)
    if is_admin:
        child = get_object_or_404(qs, id=id)
    else:
        child = get_object_or_404(qs, id=id, user_id=request.user.id)

    if request.method == 'POST':
        child.delete(using=target_db)
        messages.success(request, 'Record deleted.')
        return redirect('child_record')
    return render(request, 'delete-child.html', {'child': child, 'db_alias': target_db})

# ─────────────────────────────────────────────────────────────

@login_required
def record_detail(request):
    is_admin = _is_system_admin(request)
    children = _load_scoped_children(request)
    if children:
        first_child = children[0]
        return _child_detail_redirect(first_child.id, first_child.db_alias, is_admin)
    return redirect('child_record')

@login_required
def add_flag(request):
    _apply_field_office_db(request)
    is_admin = _is_system_admin(request)
    children = _load_scoped_children(request)
    unresolved_flags = _count_unresolved_flags(request)
    selected_child_id = request.GET.get('child', '').strip()
    selected_db = request.GET.get('db', '').strip()

    if request.method == 'POST':
        raw_child = (request.POST.get('child') or '').strip()
        flag_type = request.POST.get('flag_type', 'Absence streak')
        note      = request.POST.get('note', '')
        if raw_child:
            if is_admin and ':' in raw_child:
                db_part, id_part = raw_child.split(':', 1)
                target_db = db_part if db_part in set(get_configured_office_dbs()) else _resolve_target_db(request)
                child_id = id_part
            else:
                target_db = _resolve_target_db(request)
                child_id = raw_child

            set_db_alias(target_db)
            qs = Child.objects.using(target_db)
            child = get_object_or_404(qs, id=child_id) if is_admin else get_object_or_404(qs, id=child_id, user_id=request.user.id)
            flag  = Flag.objects.using(target_db).create(child=child, flag_type=flag_type, note=note)
            request.session['last_flag_child'] = f"{child.first_name} {child.last_name}"
            request.session['last_flag_type']  = flag.flag_type
            return redirect('flag_saved')
    return render(request, 'add-flag.html', {
        'children': children,
        'unresolved_flags': unresolved_flags,
        'selected_child_id': selected_child_id,
        'selected_db': selected_db,
    })

@login_required
def resolve_flag(request, id):
    is_admin = _is_system_admin(request)
    target_db = _resolve_target_db(request)
    set_db_alias(target_db)

    qs = Flag.objects.using(target_db).select_related('child')
    if is_admin:
        flag = get_object_or_404(qs, id=id)
    else:
        flag = get_object_or_404(qs, id=id, child__user_id=request.user.id)

    flag.is_resolved = True
    flag.save(using=target_db)
    messages.success(request, f"Flag '{flag.flag_type}' for {flag.child.first_name} {flag.child.last_name} marked as resolved.")

    if request.headers.get('x-requested-with') == 'XMLHttpRequest' or 'application/json' in request.headers.get('Accept', ''):
        child = flag.child
        remaining_child_flags = Flag.objects.using(target_db).filter(child=child, is_resolved=False).count()
        total_unresolved = _count_unresolved_flags(request)
        return JsonResponse({
            'status': 'success',
            'message': f"Flag '{flag.flag_type}' has been resolved.",
            'flag_id': flag.id,
            'child_id': child.id,
            'child_name': f"{child.first_name} {child.last_name}",
            'remaining_child_flags': remaining_child_flags,
            'total_unresolved': total_unresolved,
        })

    referer = request.META.get('HTTP_REFERER')
    if referer and 'http' in referer:
        return redirect(referer)
    return _child_detail_redirect(flag.child.id, target_db, is_admin)

@login_required
def flag_saved(request):
    child_name = request.session.get('last_flag_child', 'Child Record')
    flag_type  = request.session.get('last_flag_type', 'Flag')
    return render(request, 'flag-saved.html', {'child_name': child_name, 'flag_type': flag_type})

@login_required
def profile(request):
    profile_data = AboutMe.objects.first()
    field_office_label = ''
    if _is_system_admin(request):
        field_office_label = 'All Field Offices (System Administrator)'
    else:
        try:
            field_office_label = request.user.profile.get_field_office_display()
        except Exception:
            pass

    if request.method == 'POST':
        profile_form = ProfileUpdateForm(request.POST, user=request.user)
        if profile_form.is_valid():
            data = profile_form.cleaned_data
            unchanged = (
                data['first_name'] == request.user.first_name
                and data['last_name'] == request.user.last_name
                and data['username'] == request.user.username
                and data['email'] == request.user.email
            )
            if unchanged:
                messages.success(request, 'No changes were made to your profile.')
                return redirect('profile')
            try:
                profile_form.save()
                messages.success(request, 'Your profile details have been updated.')
                return redirect('profile')
            except IntegrityError:
                profile_form.add_error('username', 'This username or email is already in use. Please choose another.')
    else:
        profile_form = ProfileUpdateForm(user=request.user)

    return render(request, 'profile.html', {
        'profile': profile_data,
        'field_office_label': field_office_label,
        'profile_form': profile_form,
    })

@login_required
def desk_profile(request):
    return redirect('profile')

@login_required
def search(request):
    _apply_field_office_db(request)
    query = request.GET.get('q', '').strip()
    children = _load_scoped_children(request, query=query)
    return render(request, 'search.html', {'children': children, 'query': query})

@login_required
def report(request):
    _apply_field_office_db(request)
    is_admin = _is_system_admin(request)
    aliases = _get_scope_db_aliases(request)
    office_meta = _office_meta_by_db()
    user_names = _get_user_names_map() if is_admin else None

    total_children = 0
    unresolved_flags = 0
    total_attendances = 0
    flags = []

    for alias in aliases:
        def _collect_rep(a):
            c_qs = Child.objects.using(a)
            f_qs = Flag.objects.using(a)
            att_qs = Attendance.objects.using(a)
            if not is_admin:
                c_qs = c_qs.filter(user_id=request.user.id)
                f_qs = f_qs.filter(child__user_id=request.user.id)
                att_qs = att_qs.filter(child__user_id=request.user.id)
            f_rows = list(f_qs.select_related('child').order_by('-created_at'))
            _annotate_records(f_rows, a, office_meta, user_names)
            return c_qs.count(), f_qs.filter(is_resolved=False).count(), att_qs.count(), f_rows

        res = _safe_db_call(alias, _collect_rep)
        if not res:
            continue
        c_cnt, uf_cnt, att_cnt, f_rows = res
        total_children += c_cnt
        unresolved_flags += uf_cnt
        total_attendances += att_cnt
        flags.extend(f_rows)

    flags.sort(key=lambda f: f.created_at, reverse=True)

    # Reporting options
    today = timezone.localdate()
    curr_year = today.year
    curr_month = today.month

    try:
        selected_year = int(request.GET.get('year', curr_year))
        selected_month = int(request.GET.get('month', curr_month))
        if not (1 <= selected_month <= 12):
            selected_month = curr_month
    except (TypeError, ValueError):
        selected_year = curr_year
        selected_month = curr_month

    months_list = [
        {'num': m, 'name': calendar.month_name[m]}
        for m in range(1, 13)
    ]
    years_list = list(range(curr_year - 2, curr_year + 1))

    return render(request, 'report.html', {
        'total_children': total_children,
        'unresolved_flags': unresolved_flags,
        'total_attendances': total_attendances,
        'flags': flags,
        'months_list': months_list,
        'years_list': years_list,
        'selected_year': selected_year,
        'selected_month': selected_month,
        'selected_month_name': calendar.month_name[selected_month],
    })


def _report_center_name(request):
    if _is_system_admin(request):
        scope = _get_admin_scope(request)
        if scope == 'all':
            return 'Child Development Center — All Field Offices'
        if scope == 'default':
            return 'Child Development Center — General / Default'
        return f"Child Development Center — {dict(FIELD_OFFICE_CHOICES).get(scope, scope)}"
    return 'Child Development Center'


@login_required
def export_attendance_excel(request):
    """Generates and downloads a monthly attendance Excel (.xlsx) file."""
    now = timezone.localdate()
    try:
        year = int(request.GET.get('year', now.year))
        month = int(request.GET.get('month', now.month))
        if not (1 <= month <= 12):
            month = now.month
    except (TypeError, ValueError):
        year = now.year
        month = now.month

    is_admin = _is_system_admin(request)
    data = get_monthly_attendance_data(
        year, month,
        user=None if is_admin else request.user,
        db_aliases=_get_scope_db_aliases(request),
    )
    user_name = request.user.get_full_name() or request.user.username
    buf = generate_attendance_excel(data, center_name=_report_center_name(request), user_name=user_name)

    filename = f"CDC_Attendance_{data['month_name']}_{year}.xlsx"
    response = HttpResponse(
        buf.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required
def export_attendance_pdf(request):
    """Generates and downloads a monthly attendance PDF file."""
    now = timezone.localdate()
    try:
        year = int(request.GET.get('year', now.year))
        month = int(request.GET.get('month', now.month))
        if not (1 <= month <= 12):
            month = now.month
    except (TypeError, ValueError):
        year = now.year
        month = now.month

    is_admin = _is_system_admin(request)
    data = get_monthly_attendance_data(
        year, month,
        user=None if is_admin else request.user,
        db_aliases=_get_scope_db_aliases(request),
    )
    user_name = request.user.get_full_name() or request.user.username
    buf = generate_attendance_pdf(data, center_name=_report_center_name(request), user_name=user_name)

    filename = f"CDC_Attendance_{data['month_name']}_{year}.pdf"
    response = HttpResponse(buf.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required
def attendance_monthly_preview(request):
    """Renders a full print-ready HTML monthly attendance sheet with print controls."""
    now = timezone.localdate()
    try:
        year = int(request.GET.get('year', now.year))
        month = int(request.GET.get('month', now.month))
        if not (1 <= month <= 12):
            month = now.month
    except (TypeError, ValueError):
        year = now.year
        month = now.month

    is_admin = _is_system_admin(request)
    data = get_monthly_attendance_data(
        year, month,
        user=None if is_admin else request.user,
        db_aliases=_get_scope_db_aliases(request),
    )
    user_name = request.user.get_full_name() or request.user.username
    unresolved_flags = _count_unresolved_flags(request)

    months_list = [{'num': m, 'name': calendar.month_name[m]} for m in range(1, 13)]
    years_list = list(range(now.year - 2, now.year + 1))

    return render(request, 'attendance-monthly-preview.html', {
        'data': data,
        'year': year,
        'month': month,
        'user_name': user_name,
        'center_name': _report_center_name(request),
        'unresolved_flags': unresolved_flags,
        'months_list': months_list,
        'years_list': years_list,
    })


# ── SYSTEM ADMIN: USERS & FIELD OFFICES ──────────────────────

@login_required
def admin_users(request):
    """In-app System Administrator console for managing users, roles, and Field Offices."""
    if not _is_system_admin(request):
        return HttpResponseForbidden('Administrator access required.')

    create_form = AdminCreateUserForm()

    if request.method == 'POST':
        action = request.POST.get('action', '').strip()
        if action == 'create_user':
            create_form = AdminCreateUserForm(request.POST)
            if create_form.is_valid():
                new_user = create_form.save()
                messages.success(request, f"Account '{new_user.username}' created successfully.")
                return redirect('admin_users')
        else:
            target_id = request.POST.get('user_id', '').strip()
            target = get_object_or_404(User.objects.using('default'), id=target_id) if target_id.isdigit() else None
            if target is None:
                messages.error(request, 'User not found.')
                return redirect('admin_users')

            if action == 'update_office':
                new_fo = request.POST.get('field_office', '').strip()
                valid_fos = {k for k, _ in FIELD_OFFICE_CHOICES}
                if new_fo in valid_fos:
                    UserProfile.objects.using('default').update_or_create(
                        user=target, defaults={'field_office': new_fo}
                    )
                    messages.success(request, f"Updated Field Office for {target.username}.")
                else:
                    messages.error(request, 'Invalid Field Office selection.')

            elif action == 'set_role':
                role = request.POST.get('role', 'worker').strip()
                if target.id == request.user.id and role != 'superuser':
                    messages.error(request, 'You cannot remove your own superuser privileges.')
                elif role == 'superuser':
                    target.is_staff = True
                    target.is_superuser = True
                    target.save(using='default')
                    messages.success(request, f"{target.username} is now a System Superuser.")
                elif role == 'staff':
                    target.is_staff = True
                    target.is_superuser = False
                    target.save(using='default')
                    messages.success(request, f"{target.username} is now Staff Admin.")
                else:
                    target.is_staff = False
                    target.is_superuser = False
                    target.save(using='default')
                    messages.success(request, f"{target.username} is now a Day Care Worker.")

            elif action == 'approve_user':
                if target.is_active:
                    messages.info(request, f"Account '{target.username}' is already active.")
                elif EmailVerification.objects.using('default').filter(user=target).exists():
                    messages.warning(request, f"'{target.username}' has not verified their email yet.")
                else:
                    approval.approve_user(request, target)
                    messages.success(request, f"Approved '{target.username}'. They have been emailed and can now log in.")

            elif action == 'reject_user':
                if target.id == request.user.id or target.is_superuser:
                    messages.error(request, 'Cannot reject an administrator account.')
                elif target.is_active:
                    messages.error(request, f"Account '{target.username}' is already active; disable or delete it instead.")
                else:
                    uname = target.username
                    target.delete(using='default')
                    messages.success(request, f"Rejected and removed pending account '{uname}'.")

            elif action == 'toggle_active':
                if target.id == request.user.id:
                    messages.error(request, 'You cannot deactivate your own account.')
                else:
                    was_awaiting = approval.is_awaiting_approval(target)
                    target.is_active = not target.is_active
                    target.save(using='default')
                    if target.is_active:
                        EmailVerification.objects.using('default').filter(user=target).delete()
                        if was_awaiting:
                            approval.notify_approved(request, target)
                    state = (
                        'approved and activated' if (target.is_active and was_awaiting)
                        else ('activated' if target.is_active else 'deactivated')
                    )
                    messages.success(request, f"Account '{target.username}' {state}.")

            elif action == 'verify_user':
                was_inactive = not target.is_active
                target.is_active = True
                target.save(using='default')
                EmailVerification.objects.using('default').filter(user=target).delete()
                if was_inactive:
                    approval.notify_approved(request, target)
                messages.success(request, f"Account '{target.username}' verified and activated.")

            elif action == 'delete_user':
                if target.id == request.user.id:
                    messages.error(request, 'You cannot delete your own account.')
                elif target.is_superuser:
                    messages.error(request, 'Demote a superuser before deleting their account.')
                else:
                    uname = target.username
                    target.delete(using='default')
                    messages.success(request, f"User '{uname}' deleted.")

            return redirect('admin_users')

    # Gather child counts per user across all configured DBs
    child_counts_by_user = {}
    office_rows = []
    for scope_key, db_alias, label, short_label in get_office_definitions():
        def _stats(a):
            c_rows = list(Child.objects.using(a).values_list('user_id', flat=True))
            f_cnt = Flag.objects.using(a).filter(is_resolved=False).count()
            return c_rows, f_cnt
        c_uids, f_cnt = _safe_db_call(db_alias, _stats, fallback=([], 0))
        for uid in c_uids:
            if uid is not None:
                child_counts_by_user[uid] = child_counts_by_user.get(uid, 0) + 1
        office_rows.append({
            'scope_key': scope_key,
            'db_alias': db_alias,
            'label': label,
            'short_label': short_label,
            'children_count': len(c_uids),
            'active_flags': f_cnt,
            'workers_count': UserProfile.objects.using('default').filter(field_office=scope_key).count()
            if scope_key != 'default' else User.objects.using('default').filter(profile__isnull=True).count(),
        })

    pending_ids = set(EmailVerification.objects.using('default').values_list('user_id', flat=True))
    users = list(User.objects.using('default').select_related('profile').order_by('-is_superuser', '-is_staff', 'username'))
    user_rows = []
    for u in users:
        try:
            fo_code = u.profile.field_office
            fo_display = u.profile.get_field_office_display()
        except UserProfile.DoesNotExist:
            fo_code = ''
            fo_display = 'Not assigned (Default)'
        if u.is_superuser:
            role_key, role_label = 'superuser', 'Superuser'
        elif u.is_staff:
            role_key, role_label = 'staff', 'Staff Admin'
        else:
            role_key, role_label = 'worker', 'Day Care Worker'
        is_pending_otp = (not u.is_active) and (u.id in pending_ids)
        is_awaiting_approval = (not u.is_active) and (u.id not in pending_ids)
        user_rows.append({
            'user': u,
            'fo_code': fo_code,
            'fo_display': fo_display,
            'role_key': role_key,
            'role_label': role_label,
            'is_pending_otp': is_pending_otp,
            'is_awaiting_approval': is_awaiting_approval,
            'children_count': child_counts_by_user.get(u.id, 0),
        })

    pending_approval_rows = [row for row in user_rows if row['is_awaiting_approval']]

    return render(request, 'admin-users.html', {
        'user_rows': user_rows,
        'pending_approval_rows': pending_approval_rows,
        'office_rows': office_rows,
        'field_office_choices': FIELD_OFFICE_CHOICES,
        'create_form': create_form,
        'unresolved_flags': _count_unresolved_flags(request),
    })



