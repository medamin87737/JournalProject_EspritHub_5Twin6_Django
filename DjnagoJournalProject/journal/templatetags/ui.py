from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def query(context, **changes):
    """Current query string with some parameters replaced (None or '' removes them)."""
    params = context['request'].GET.copy()
    for key, value in changes.items():
        if value in (None, ''):
            params.pop(key, None)
        else:
            params[key] = value
    encoded = params.urlencode()
    return f'?{encoded}' if encoded else '?'


@register.filter
def initials(user):
    name = (user.get_full_name() or user.get_username()).strip()
    parts = [p for p in name.split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[1][0]).upper()
    return name[:2].upper()


@register.filter
def display_name(user):
    return user.first_name or user.get_username()


@register.simple_tag(takes_context=True)
def active(context, *url_names, css='is-active'):
    match = context['request'].resolver_match
    if not match:
        return ''
    current = f'{match.namespace}:{match.url_name}' if match.namespace else match.url_name
    return css if current in url_names else ''
