from django import template
from django.utils.translation import gettext as _

register = template.Library()


@register.filter
def bar_pct(value, maximum):
    """Width of a bar in % of the largest one (0 stays 0, a non-zero bar stays visible)."""
    if not value or not maximum:
        return 0
    return max(round(100 * value / maximum), 2)


@register.filter
def short_duration(delta):
    """timedelta -> '1 j 4 h' or '3 h 20 min'."""
    if delta is None:
        return "—"
    minutes = int(delta.total_seconds() // 60)
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    if days:
        return _("%(d)s j %(h)s h") % {"d": days, "h": hours}
    if hours:
        return _("%(h)s h %(m)s min") % {"h": hours, "m": minutes}
    return _("%(m)s min") % {"m": minutes}
