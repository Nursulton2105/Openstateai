import json
from django.shortcuts import render
from django.urls import reverse
from django.db.models import F, Sum, Count
from officials.models import Official, Asset, Tender
from organizations.models import Organization


def analyzer(request):
    """Lifestyle vs Income Analyzer"""
    
    # Eng yuqori mismatch
    officials = Official.objects.all().order_by('-risk_score')[:20]
    
    # Chart data - scatter plot uchun
    scatter_data = []
    for o in Official.objects.all():
        assets_total = o.assets.aggregate(total=Sum('value'))['total'] or 0
        scatter_data.append({
            'name': o.full_name,
            'income': float(o.declared_income),
            'assets': float(assets_total),
            'risk': float(o.risk_score),
            'id': o.id,
        })
    
    # Tashkilotlar bo'yicha scatter: radar ma'lumotlari bo'lsa — haqiqiy xaridlar,
    # bo'lmasa — mavjud Organization (ochiqlik vs AI risk) ma'lumotlari.
    org_scatter = []
    org_source = 'organizations'
    try:
        from radar.models import OrgProfile
        profiles = OrgProfile.objects.filter(openness_score__isnull=False, total_value__gt=0)
        if profiles.exists():
            org_source = 'radar'
            for p in profiles:
                org_scatter.append({
                    'name': p.name, 'x': float(p.openness_score), 'y': float(p.total_value),
                    'risk': float(p.risk_score), 'signals': p.signals_count,
                    'url': reverse('radar:org_detail', args=[p.pk]),
                })
    except Exception:
        pass
    if not org_scatter:
        for o in Organization.objects.all():
            org_scatter.append({
                'name': o.name, 'x': float(o.openness_score), 'y': float(o.risk_score),
                'risk': float(o.risk_score), 'signals': o.officials.count(),
                'url': reverse('organizations:detail', args=[o.pk]),
            })

    context = {
        'officials': officials,
        'scatter_data': scatter_data,
        'org_scatter_data': json.dumps(org_scatter),
        'org_source': org_source,
    }
    return render(request, 'analysis/analyzer.html', context)


def wealth_growth(request):
    """Boylik o'sishi tahlili"""
    context = {}
    return render(request, 'analysis/wealth_growth.html', context)


def tender_anomaly(request):
    """Tender anomaliyalari"""
    suspicious_tenders = Tender.objects.filter(is_suspicious=True).order_by('-value')
    
    context = {
        'suspicious_tenders': suspicious_tenders,
        'total_suspicious_value': suspicious_tenders.aggregate(total=Sum('value'))['total'] or 0,
    }
    return render(request, 'analysis/tender_anomaly.html', context)
