"""Who may do what. Every permission rule of the application lives here.

Views and templates ask these functions instead of comparing roles
themselves, so a rule changes in one place and is tested in one place.
Which *tickets* a user may see is decided by Ticket.objects.visible_to().
"""

from django.contrib.auth.mixins import AccessMixin

from .models import User

ADMIN, MANAGER, TECHNICIAN, CLIENT = (
    User.Role.ADMIN,
    User.Role.MANAGER,
    User.Role.TECHNICIAN,
    User.Role.CLIENT,
)
STAFF_ROLES = frozenset({ADMIN, MANAGER, TECHNICIAN})


def can_view_customers(user) -> bool:
    return user.is_authenticated and user.role in STAFF_ROLES


def can_manage_customers(user) -> bool:
    return user.is_authenticated and user.role in {ADMIN, MANAGER}


def can_edit_ticket(user) -> bool:
    """Change category, priority, assignee, tags (status has its own workflow)."""
    return user.is_authenticated and user.role in STAFF_ROLES


def can_delete_ticket(user) -> bool:
    # Deleting erases the history: administrators only. Others close tickets.
    return user.is_authenticated and user.role == ADMIN


def can_see_internal_notes(user) -> bool:
    return user.is_authenticated and user.role in STAFF_ROLES


def can_manage_interventions(user) -> bool:
    return user.is_authenticated and user.role in STAFF_ROLES


def can_take_ticket(user) -> bool:
    return user.is_authenticated and user.role == TECHNICIAN


def can_view_dashboard(user) -> bool:
    return user.is_authenticated and user.role in STAFF_ROLES


def can_use_ai(user) -> bool:
    """Ask for and review AI suggestions. Clients never see the AI panel."""
    return user.is_authenticated and user.role in STAFF_ROLES


class PermissionRequiredMixin(AccessMixin):
    """Class-based view guard: set `permission` to one of the functions above.

    Anonymous users are sent to the login page; logged-in users without the
    permission get a 403 Forbidden.
    """

    permission = None

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not self.permission(request.user):
            self.raise_exception = True
            return self.handle_no_permission()
        return super().dispatch(request, *args, **kwargs)
