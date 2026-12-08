"""
FieldOfficeRouter
─────────────────
Routes Child, Attendance, and Flag reads/writes to the database that
belongs to the currently-active field office.

The active database alias is stored in a thread-local variable
(`_db_alias`) so each request can set it independently.

Usage in views:
    from MyNewApp.db_router import set_db_alias
    set_db_alias(request.user.profile.db_alias)
"""

import threading

_thread_local = threading.local()

# Models that live in a field-office database
_FO_MODELS = {'child', 'attendance', 'flag'}

# Models that always live in the default DB (auth, sessions, profiles…)
_DEFAULT_MODELS = {'user', 'userprofile', 'permission', 'group',
                   'contenttype', 'session', 'logentry',
                   'mymodel', 'testmodel', 'aboutme'}


def set_db_alias(alias: str):
    """Call this at the top of any view that touches field-office data."""
    _thread_local.db_alias = alias


def get_db_alias() -> str:
    return getattr(_thread_local, 'db_alias', 'default')


class FieldOfficeRouter:
    """
    • Child / Attendance / Flag  →  current field-office DB
    • Everything else            →  default DB
    """

    def _is_fo_model(self, model) -> bool:
        return model.__name__.lower() in _FO_MODELS

    def db_for_read(self, model, **hints):
        if self._is_fo_model(model):
            return get_db_alias()
        return 'default'

    def db_for_write(self, model, **hints):
        if self._is_fo_model(model):
            return get_db_alias()
        return 'default'

    def allow_relation(self, obj1, obj2, **hints):
        # Allow relations within the same database group
        return True

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        if model_name and model_name.lower() in _FO_MODELS:
            # Migrate FO tables to FO databases (and default for fallback/tests)
            return True
        # Migrate all other tables only to the default DB
        return db == 'default'


class FieldOfficeMiddleware:
    """Sets the thread-local DB alias for the logged-in user on every request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        alias = 'default'
        if getattr(request, 'user', None) and request.user.is_authenticated:
            if request.user.is_superuser:
                scope = 'all'
                if hasattr(request, 'session'):
                    scope = request.session.get('admin_office_scope', 'all')
                alias = scope_to_db_alias(scope) or 'default'
            else:
                try:
                    alias = request.user.profile.db_alias
                except Exception:
                    alias = 'default'
        set_db_alias(alias)
        try:
            return self.get_response(request)
        finally:
            set_db_alias('default')


def get_office_definitions():
    """Returns ordered [(scope_key, db_alias, label, short_label), ...] lazily."""
    from MyNewApp.models import FIELD_OFFICE_CHOICES, FIELD_OFFICE_DB_MAP

    defs = []
    for key, label in FIELD_OFFICE_CHOICES:
        db_alias = FIELD_OFFICE_DB_MAP.get(key)
        if db_alias:
            short = f"{key.upper()} · {label.split('—')[-1].replace('District', '').strip()}"
            defs.append((key, db_alias, label, short))
    defs.append(('default', 'default', 'General / Default Office', 'Default'))
    return defs


def scope_to_db_alias(scope: str):
    """Maps a scope key ('fo1'..'fo7', 'default') or db_alias to its db alias, or None for 'all'."""
    if not scope or scope == 'all':
        return None
    from MyNewApp.models import FIELD_OFFICE_DB_MAP
    if scope == 'default':
        return 'default'
    if scope in FIELD_OFFICE_DB_MAP:
        return FIELD_OFFICE_DB_MAP[scope]
    if scope in FIELD_OFFICE_DB_MAP.values():
        return scope
    return None


def get_configured_office_dbs():
    """Returns all configured office DB aliases in display order."""
    from django.conf import settings
    return [
        db_alias
        for _, db_alias, _, _ in get_office_definitions()
        if db_alias in settings.DATABASES
    ]
