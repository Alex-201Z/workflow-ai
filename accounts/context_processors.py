from . import permissions


def user_permissions(request):
    """Expose permission checks to templates, e.g. {% if perms_wf.manage_customers %}."""
    user = request.user
    return {
        "perms_wf": {
            "view_customers": permissions.can_view_customers(user),
            "manage_customers": permissions.can_manage_customers(user),
            "edit_ticket": permissions.can_edit_ticket(user),
            "delete_ticket": permissions.can_delete_ticket(user),
            "see_internal_notes": permissions.can_see_internal_notes(user),
            "manage_interventions": permissions.can_manage_interventions(user),
            "take_ticket": permissions.can_take_ticket(user),
            "use_ai": permissions.can_use_ai(user),
            "view_dashboard": permissions.can_view_dashboard(user),
        }
    }
