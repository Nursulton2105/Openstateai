from pathlib import Path

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import Count, Sum, Q
from django.shortcuts import render, get_object_or_404
from django.urls import reverse

from .models import (Contract, Signal, OrgProfile, SupplierProfile, ImportLog,
                     BlacklistEntry, OpennessEntry, CivilDeal)
from .services.textutils import name_key

from .services.loader import FILE_DESCRIPTIONS
EXPECTED_FILES = list(FILE_DESCRIPTIONS.items())


def _org_points():
    pts = []
    for p in OrgProfile.objects.all():
        pts.append({
            'id': p.pk, 'name': p.name, 'value': float(p.total_value), 'contracts': p.contracts_count,
            'suppliers': p.suppliers_count, 'share': round(p.top_share * 100, 1),
            'openness': p.openness_score, 'risk': round(p.risk_score, 1), 'signals': p.signals_count,
            'level': p.risk_level, 'url': reverse('radar:org_detail', args=[p.pk]),
        })
    return pts


def _supplier_points(limit=1500):
    pts = []
    for p in SupplierProfile.objects.order_by('-total_value')[:limit]:
        pts.append({'id': p.pk, 'name': p.name, 'value': float(p.total_value), 'contracts': p.contracts_count,
                    'buyers': p.buyers_count, 'risk': round(p.risk_score, 1), 'blacklisted': p.is_blacklisted,
                    'url': reverse('radar:supplier_detail', args=[p.pk])})
    return pts


def home(request):
    has_data = Contract.objects.exists()
    sev = {r['severity']: r['n'] for r in Signal.objects.values('severity').annotate(n=Count('id'))}
    kinds = list(Signal.objects.values('kind').annotate(n=Count('id'), v=Sum('amount')).order_by('-n'))
    kind_names = dict(Signal.KINDS)
    for k in kinds:
        k['label'] = kind_names.get(k['kind'], k['kind'])
    total_value = Contract.objects.aggregate(s=Sum('amount'))['s'] or 0
    flagged_value = Signal.objects.filter(severity__in=['critical', 'high']).aggregate(s=Sum('amount'))['s'] or 0
    ctx = {
        'has_data': has_data,
        'contracts_count': Contract.objects.count(),
        'total_value': total_value,
        'flagged_value': flagged_value,
        'signals_count': Signal.objects.count(),
        'sev': {k: sev.get(k, 0) for k in ('critical', 'high', 'medium', 'low')},
        'kinds': kinds,
        'top_signals': Signal.objects.filter(severity__in=['critical', 'high'])[:8],
        'top_orgs': OrgProfile.objects.filter(signals_count__gt=0)[:8],
        'top_suppliers': SupplierProfile.objects.filter(risk_score__gt=0)[:6],
        'blacklist_count': BlacklistEntry.objects.count(),
        'openness_count': OpennessEntry.objects.count(),
        'civil_count': CivilDeal.objects.count(),
        'org_points': _org_points() if has_data else [],
    }
    return render(request, 'radar/home.html', ctx)


def signal_list(request):
    qs = Signal.objects.all()
    kind, sev, q = request.GET.get('kind'), request.GET.get('severity'), request.GET.get('q', '').strip()
    if kind:
        qs = qs.filter(kind=kind)
    if sev:
        qs = qs.filter(severity=sev)
    if q:
        qs = qs.filter(Q(title__icontains=q) | Q(buyer__icontains=q) | Q(supplier__icontains=q) | Q(supplier_stir=q))
    page = Paginator(qs, 25).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return render(request, 'radar/signals.html', {
        'page': page, 'kinds': Signal.KINDS, 'sel_kind': kind, 'sel_sev': sev, 'q': q,
        'qs': params.urlencode(), 'total': qs.count(),
    })


def org_list(request):
    qs = OrgProfile.objects.all()
    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(stir=q))
    order = request.GET.get('order', '-risk_score')
    if order in ('-risk_score', '-total_value', '-contracts_count', '-top_share', 'openness_score', '-signals_count'):
        qs = qs.order_by(order, '-total_value')
    page = Paginator(qs, 30).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return render(request, 'radar/orgs.html', {'page': page, 'q': q, 'order': order, 'qs': params.urlencode()})


def org_detail(request, pk):
    org = get_object_or_404(OrgProfile, pk=pk)
    key = org.stir or org.name_key
    cqs = Contract.objects.filter(Q(buyer_stir=org.stir) if org.stir else Q(buyer=org.name))
    suppliers = (cqs.values('supplier', 'supplier_stir').annotate(n=Count('id'), v=Sum('amount')).order_by('-v')[:10])
    sigs = Signal.objects.filter(buyer__iexact=org.name)[:30]
    monthly = {}
    for c in cqs.exclude(date=None).values('date', 'amount'):
        k = c['date'].strftime('%Y-%m')
        monthly[k] = monthly.get(k, 0) + float(c['amount'])
    return render(request, 'radar/org_detail.html', {
        'org': org, 'suppliers': suppliers, 'signals': sigs, 'contracts': cqs.order_by('-amount')[:25],
        'monthly': [[k, v] for k, v in sorted(monthly.items())],
    })


def supplier_list(request):
    qs = SupplierProfile.objects.all()
    q = request.GET.get('q', '').strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(stir=q))
    if request.GET.get('blacklisted'):
        qs = qs.filter(is_blacklisted=True)
    order = request.GET.get('order', '-risk_score')
    if order in ('-risk_score', '-total_value', '-contracts_count', '-buyers_count'):
        qs = qs.order_by(order, '-total_value')
    page = Paginator(qs, 30).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    return render(request, 'radar/suppliers.html', {'page': page, 'q': q, 'order': order, 'qs': params.urlencode(),
                                                    'only_bl': bool(request.GET.get('blacklisted'))})


def supplier_detail(request, pk):
    sup = get_object_or_404(SupplierProfile, pk=pk)
    cqs = Contract.objects.filter(Q(supplier_stir=sup.stir) if sup.stir else Q(supplier=sup.name))
    buyers = cqs.values('buyer').annotate(n=Count('id'), v=Sum('amount')).order_by('-v')[:10]
    sigs = Signal.objects.filter(Q(supplier_stir=sup.stir) if sup.stir else Q(supplier=sup.name))[:30]
    return render(request, 'radar/supplier_detail.html', {
        'sup': sup, 'buyers': buyers, 'signals': sigs, 'contracts': cqs.order_by('-amount')[:25]})


def scatter(request):
    return render(request, 'radar/scatter.html', {
        'org_points': _org_points(), 'supplier_points': _supplier_points(),
        'has_data': OrgProfile.objects.exists()})


def data_status(request):
    data_dir = Path(settings.BASE_DIR) / 'data'
    present = {p.name for p in data_dir.glob('*')} if data_dir.exists() else set()
    files = [{'name': n, 'desc': d, 'present': n in present} for n, d in EXPECTED_FILES]
    extra = sorted(present - {n for n, _ in EXPECTED_FILES} - {'README.md', 'sources.json', '.gitkeep'})
    return render(request, 'radar/data_status.html', {
        'files': files, 'extra': extra, 'logs': ImportLog.objects.all(), 'data_dir': data_dir})


def method(request):
    from .services.signals import THRESHOLDS
    return render(request, 'radar/method.html', {'thresholds': THRESHOLDS})
