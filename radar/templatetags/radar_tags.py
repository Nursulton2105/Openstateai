from django import template

register = template.Library()

SEV = {'critical': 'Kritik', 'high': 'Yuqori', 'medium': "O'rta", 'low': 'Past'}


@register.filter
def money(value):
    """1 250 000 000 → 1.25 mlrd; 35 400 000 → 35.4 mln"""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return '—'
    a = abs(v)
    if a >= 1e12:
        return f"{v/1e12:.2f} trln"
    if a >= 1e9:
        return f"{v/1e9:.2f} mlrd"
    if a >= 1e6:
        return f"{v/1e6:.1f} mln"
    if a >= 1e3:
        return f"{v/1e3:.0f} ming"
    return f"{v:.0f}"


@register.filter
def spaced(value):
    try:
        return f"{float(value):,.0f}".replace(',', ' ')
    except (TypeError, ValueError):
        return '—'


@register.filter
def sev_label(value):
    return SEV.get(value, value)


@register.filter
def pct(value):
    try:
        return f"{float(value)*100:.0f}%"
    except (TypeError, ValueError):
        return '—'


@register.inclusion_tag('radar/_summary.html')
def radar_summary():
    """Eski dashboard sahifasiga radar xulosasini qo'shadi (dashboard kodini o'zgartirmasdan)."""
    from radar.models import Contract, Signal
    from django.db.models import Sum
    n = Contract.objects.count()
    return {
        'has_data': n > 0, 'contracts': n,
        'total': Contract.objects.aggregate(s=Sum('amount'))['s'] or 0,
        'critical': Signal.objects.filter(severity='critical').count(),
        'high': Signal.objects.filter(severity='high').count(),
        'top': Signal.objects.filter(severity__in=['critical', 'high'])[:3],
    }
