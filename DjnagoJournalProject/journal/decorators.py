from functools import wraps

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect


def member_required(view):
    """Journal pages belong to the user role; administrators work in the back-office."""

    @wraps(view)
    @login_required
    def wrapper(request, *args, **kwargs):
        if request.user.is_admin:
            return redirect('backoffice:dashboard')
        return view(request, *args, **kwargs)

    return wrapper
