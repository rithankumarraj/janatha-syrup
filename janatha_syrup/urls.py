from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.views.static import serve
from shop import admin_views

urlpatterns = [
    path('admin/login/', admin_views.admin_login, name='admin_login'),
    path('admin/logout/', admin_views.admin_logout, name='admin_logout'),
    path('admin/', admin_views.admin_dashboard, name='admin_dashboard'),
    path('admin/products/', admin_views.admin_products, name='admin_products'),
    path('admin/products/<int:product_id>/delete/', admin_views.admin_product_delete, name='admin_product_delete'),
    path('admin/products/<int:product_id>/pincodes/', admin_views.admin_product_pincodes, name='admin_product_pincodes'),
    path('admin/district-pincodes/', admin_views.admin_district_pincodes, name='admin_district_pincodes'),
    path('admin/billing/', admin_views.admin_billing, name='admin_billing'),
    path('admin/packing/', admin_views.admin_packing, name='admin_packing'),
    path('admin/shipping/', admin_views.admin_shipping, name='admin_shipping'),
    path('admin/orders/', admin_views.admin_orders, name='admin_orders'),
    path('admin/orders/<str:order_number>/', admin_views.admin_order_detail, name='admin_order_detail'),
    path('admin/offers/', admin_views.admin_offers, name='admin_offers'),
    path('admin/banners/', admin_views.admin_banners, name='admin_banners'),
    path('admin/recipes/', admin_views.admin_recipes, name='admin_recipes'),
    path('admin/messages/', admin_views.admin_details_messages, name='admin_details_messages'),
    path('admin/users/', admin_views.admin_users_visitors, name='admin_users_visitors'),
    path('admin/reports/', admin_views.admin_reports, name='admin_reports'),
    path('admin/export/', admin_views.admin_export_csv, name='admin_export_csv'),
    path('django-admin/', admin.site.urls),
    path('', include('shop.urls')),
    re_path(r'^media/(?P<path>.*)$', serve, {'document_root': settings.MEDIA_ROOT}),
]

