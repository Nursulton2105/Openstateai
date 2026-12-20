from django.urls import path
from . import views

app_name = 'radar'

urlpatterns = [
    path('', views.home, name='home'),
    path('signals/', views.signal_list, name='signals'),
    path('orgs/', views.org_list, name='orgs'),
    path('orgs/<int:pk>/', views.org_detail, name='org_detail'),
    path('suppliers/', views.supplier_list, name='suppliers'),
    path('suppliers/<int:pk>/', views.supplier_detail, name='supplier_detail'),
    path('scatter/', views.scatter, name='scatter'),
    path('data/', views.data_status, name='data'),
    path('method/', views.method, name='method'),
]
