"""Display helpers for the dashboard templates."""
from datetime import timedelta

from django import template
from django.utils import timezone

register = template.Library()


@register.filter
def hm(value: timedelta | None) -> str:
    """3 h 05 m · 45 m · — (nothing). Minutes are floored, never rounded up."""
    if not value:
        return "—"
    minutes = int(value.total_seconds() // 60)
    if minutes < 1:
        return "<1 m"
    if minutes < 60:
        return f"{minutes} m"
    return f"{minutes // 60} h {minutes % 60:02d} m"


@register.filter
def minutes(value: timedelta | None) -> int:
    return int(value.total_seconds() // 60) if value else 0


@register.filter
def pct(value: timedelta | None, scale: timedelta) -> float:
    """Share of `scale` as a CSS percentage, 0–100."""
    if not value or not scale:
        return 0
    return round(min(value / scale, 1) * 100, 2)


@register.filter
def since(value) -> str:
    """'just now', '2 h ago', 'yesterday', '4 days ago', or '—'."""
    if not value:
        return "—"
    delta = timezone.now() - value
    if delta < timedelta(minutes=5):
        return "just now"
    if delta < timedelta(hours=1):
        return f"{int(delta.total_seconds() // 60)} min ago"
    if delta < timedelta(hours=24):
        return f"{int(delta.total_seconds() // 3600)} h ago"
    days = delta.days
    return "yesterday" if days == 1 else f"{days} days ago"


@register.filter
def quiet(value, days: int = 3) -> bool:
    """No activity for `days` or more. Shown as muted text, never as a warning colour."""
    return value is None or timezone.now() - value >= timedelta(days=days)


@register.filter
def get(mapping, key):
    return mapping.get(key) if hasattr(mapping, "get") else None


@register.filter
def change(now: timedelta | None, before: timedelta | None) -> str:
    """Signed difference for 'vs the 7 days before': '+1 h 20 m', '−30 m', 'same',
    or 'new' when there was nothing before. Under a minute either way counts as 'same'."""
    now, before = now or timedelta(), before or timedelta()
    if not before and now >= timedelta(minutes=1):
        return "new"
    diff = now - before
    if abs(diff) < timedelta(minutes=1):
        return "same"
    return ("+" if diff > timedelta() else "−") + hm(abs(diff))
