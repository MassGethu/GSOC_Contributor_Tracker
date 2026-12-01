"""{% onboarding_flow as flow %} + web/_steps.html: the Sign in → Privacy → Your repo → Connect stepper, shown only
while a student is still setting up (it disappears once their first data arrives)."""
from django import template

from tracker.models import Student

from ..setup import onboarding

register = template.Library()


@register.simple_tag(takes_context=True)
def onboarding_flow(context):
    """{% onboarding_flow as flow %} — None once the student is set up."""
    request = context.get("request")
    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return None
    return onboarding(Student.objects.filter(user=user).first())
