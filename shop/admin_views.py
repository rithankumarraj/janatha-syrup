from functools import wraps
from decimal import Decimal, InvalidOperation
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib import messages
from django.db.models import Sum, Count, Q
from django.utils import timezone
from django.utils.text import slugify
from django.views.decorators.http import require_POST

from .models import (
    Category, Product, Order, OrderItem,
    ContactMessage, NewsletterSubscriber,
    Offer, SiteSettings, VisitorLog,
    PackingPackage, IndiaPostPincode, HeroBanner, Recipe
)


def staff_required(view_func):
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated or not request.user.is_staff:
            return redirect(f'/admin/login/?next={request.path}')
        return view_func(request, *args, **kwargs)
    return _wrapped


def _sidebar_counts():
    return {
        'sb_pending_orders': Order.objects.filter(status='pending').count(),
        'sb_in_stock': Product.objects.filter(in_stock=True).count(),
        'sb_out_stock': Product.objects.filter(in_stock=False).count(),
        'sb_unread_msgs': ContactMessage.objects.filter(is_read=False).count(),
        'sb_today_date': timezone.localdate().strftime('%A, %d %B %Y'),
    }


def _to_decimal(val, default=Decimal('0')):
    try:
        if val is None or str(val).strip() == '':
            return default
        return Decimal(str(val).strip())
    except (InvalidOperation, ValueError):
        return default


# ─── Auth ─────────────────────────────────────────────────────────────
def admin_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect('admin_dashboard')
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')
        user = authenticate(request, username=username, password=password)
        if user is not None and user.is_staff:
            login(request, user)
            next_url = request.GET.get('next') or request.POST.get('next') or '/admin/'
            return redirect(next_url)
        messages.error(request, 'Invalid staff credentials.')
    return render(request, 'admin_panel/login.html')


def admin_logout(request):
    logout(request)
    return redirect('admin_login')


# ─── 1. Dashboard ─────────────────────────────────────────────────────
@staff_required
def admin_dashboard(request):
    today = timezone.localdate()
    orders = Order.objects.all()
    total_revenue = orders.exclude(status='cancelled').aggregate(s=Sum('total'))['s'] or Decimal('0')
    today_orders = orders.filter(created_at__date=today).count()
    today_revenue = orders.filter(created_at__date=today).exclude(status='cancelled').aggregate(s=Sum('total'))['s'] or Decimal('0')

    status_counts = {
        code: orders.filter(status=code).count()
        for code, _ in Order.STATUS_CHOICES
    }
    total_orders_count = orders.count() or 1
    fulfillment_rows = [
        {
            'label': 'Delivered',
            'count': status_counts.get('delivered', 0),
            'pct': round((status_counts.get('delivered', 0) / total_orders_count) * 100) if orders.count() else 0,
            'color': '#D41920',
        },
        {
            'label': 'Shipped',
            'count': status_counts.get('shipped', 0),
            'pct': round((status_counts.get('shipped', 0) / total_orders_count) * 100) if orders.count() else 0,
            'color': '#f97316',
        },
        {
            'label': 'Pending',
            'count': status_counts.get('pending', 0) + status_counts.get('confirmed', 0) + status_counts.get('processing', 0),
            'pct': round(((status_counts.get('pending', 0) + status_counts.get('confirmed', 0) + status_counts.get('processing', 0)) / total_orders_count) * 100) if orders.count() else 0,
            'color': '#eab308',
        },
        {
            'label': 'Cancelled',
            'count': status_counts.get('cancelled', 0),
            'pct': round((status_counts.get('cancelled', 0) / total_orders_count) * 100) if orders.count() else 0,
            'color': '#94a3b8',
        },
    ]

    avg_order_value = round(total_revenue / orders.exclude(status='cancelled').count(), 2) if orders.exclude(status='cancelled').exists() else Decimal('0')
    monthly_target = Decimal('50000')
    sales_target_pct = min(100, int((total_revenue / monthly_target) * 100)) if total_revenue > 0 else 0

    products = Product.objects.all()
    in_stock_count = products.filter(in_stock=True).count()
    out_of_stock_count = products.filter(in_stock=False).count()

    total_visitors = VisitorLog.objects.count()
    today_visitors = VisitorLog.objects.filter(visit_date=today).count()
    unique_visitors = VisitorLog.objects.values('ip_address').distinct().count()

    unread_messages = ContactMessage.objects.filter(is_read=False).count()
    active_offers = Offer.objects.filter(is_active=True).count()
    total_users = User.objects.count()
    subscribers_count = NewsletterSubscriber.objects.count()

    top_products = (
        OrderItem.objects.values('product_name')
        .annotate(qty=Sum('quantity'), revenue=Sum('price'))
        .order_by('-qty')[:5]
    )

    # Last 6 months analytics for Chart.js
    import json
    from datetime import date
    monthly_labels = []
    monthly_revenue = []
    monthly_orders = []
    for i in range(5, -1, -1):
        m = today.month - i
        y = today.year
        while m <= 0:
            m += 12
            y -= 1
        month_start = date(y, m, 1)
        if m == 12:
            next_month = date(y + 1, 1, 1)
        else:
            next_month = date(y, m + 1, 1)
        m_orders = orders.filter(created_at__date__gte=month_start, created_at__date__lt=next_month)
        m_rev = m_orders.exclude(status='cancelled').aggregate(s=Sum('total'))['s'] or Decimal('0')
        monthly_labels.append(month_start.strftime('%b %y'))
        monthly_revenue.append(float(m_rev))
        monthly_orders.append(m_orders.count())

    status_chart_data = [
        status_counts.get('pending', 0),
        status_counts.get('confirmed', 0) + status_counts.get('processing', 0) + status_counts.get('shipped', 0),
        status_counts.get('delivered', 0),
        status_counts.get('cancelled', 0),
    ]

    context = {
        'active_page': 'dashboard',
        'total_revenue': total_revenue,
        'today_revenue': today_revenue,
        'total_orders': orders.count(),
        'today_orders': today_orders,
        'avg_order_value': avg_order_value,
        'sales_target_pct': sales_target_pct,
        'monthly_target': monthly_target,
        'fulfillment_rows': fulfillment_rows,
        'status_counts': status_counts,
        'total_products': products.count(),
        'in_stock_count': in_stock_count,
        'out_of_stock_count': out_of_stock_count,
        'total_visitors': total_visitors,
        'today_visitors': today_visitors,
        'unique_visitors': unique_visitors,
        'unread_messages': unread_messages,
        'active_offers': active_offers,
        'total_users': total_users,
        'subscribers_count': subscribers_count,
        'recent_orders': orders[:6],
        'recent_messages': ContactMessage.objects.all()[:5],
        'recent_visitors': VisitorLog.objects.all()[:6],
        'top_products': top_products,
        'monthly_labels_json': json.dumps(monthly_labels),
        'monthly_revenue_json': json.dumps(monthly_revenue),
        'monthly_orders_json': json.dumps(monthly_orders),
        'status_chart_json': json.dumps(status_chart_data),
        **_sidebar_counts(),
    }
    return render(request, 'admin_panel/dashboard.html', context)


# ─── 2. Products ──────────────────────────────────────────────────────
@staff_required
def admin_products(request):
    if request.method == 'POST':
        action = request.POST.get('action', 'save_product')
        if action == 'add_category':
            cat_name = request.POST.get('category_name', '').strip()
            if cat_name:
                Category.objects.get_or_create(
                    slug=slugify(cat_name),
                    defaults={'name': cat_name}
                )
                messages.success(request, f'Category "{cat_name}" added.')
            return redirect('admin_products')

        product_id = request.POST.get('product_id')
        if product_id:
            product = get_object_or_404(Product, id=product_id)
            msg = 'Product updated successfully.'
        else:
            product = Product()
            msg = 'Product created successfully.'

        product.name = request.POST.get('name', '').strip()
        raw_slug = request.POST.get('slug', '').strip()
        product.slug = raw_slug or slugify(product.name)
        cat_val = request.POST.get('category', '').strip()
        new_cat_name = request.POST.get('new_category_name', '').strip()
        if cat_val == '__new__' and new_cat_name:
            cat_obj, _ = Category.objects.get_or_create(
                slug=slugify(new_cat_name),
                defaults={'name': new_cat_name}
            )
            product.category = cat_obj
        else:
            product.category_id = cat_val
        product.size = request.POST.get('size', '750ml')
        product.description = request.POST.get('description', '').strip()
        product.ingredients = request.POST.get('ingredients', '').strip()
        product.price = _to_decimal(request.POST.get('price'), Decimal('150'))
        dp = request.POST.get('discount_price', '').strip()
        product.discount_price = _to_decimal(dp) if dp else None
        product.cost_price = _to_decimal(request.POST.get('cost_price'))
        product.tax_percent = _to_decimal(request.POST.get('tax_percent'))
        product.packing_cost = _to_decimal(request.POST.get('packing_cost'))
        product.shipping_cost = _to_decimal(request.POST.get('shipping_cost'))
        product.in_stock = request.POST.get('in_stock') == 'on'
        product.featured = request.POST.get('featured') == 'on'

        if request.FILES.get('image'):
            product.image = request.FILES['image']
        if request.FILES.get('secondary_image'):
            product.secondary_image = request.FILES['secondary_image']

        product.save()
        messages.success(request, msg)
        return redirect('admin_products')

    q = request.GET.get('q', '').strip()
    cat_id = request.GET.get('category', '').strip()
    products = Product.objects.select_related('category').all()
    if q:
        products = products.filter(Q(name__icontains=q) | Q(description__icontains=q))
    if cat_id:
        products = products.filter(category_id=cat_id)

    edit_product = None
    edit_id = request.GET.get('edit')
    if edit_id:
        edit_product = get_object_or_404(Product, id=edit_id)

    return render(request, 'admin_panel/products.html', {
        'active_page': 'products',
        'products': products,
        'categories': Category.objects.all(),
        'size_choices': Product.SIZE_CHOICES,
        'edit_product': edit_product,
        'states': list(IndiaPostPincode.objects.values_list('state', flat=True).distinct().order_by('state')),
        'q': q,
        'cat_id': cat_id,
        **_sidebar_counts(),
    })


@staff_required
@require_POST
def admin_product_delete(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    name = product.name
    product.delete()
    messages.success(request, f'Deleted "{name}".')
    return redirect('admin_products')


# ─── 3. Products Billing (2 Subpages: Pricing & Tax) ───────────────────
@staff_required
def admin_billing(request):
    tab = request.GET.get('tab', 'pricing')
    if tab not in ('pricing', 'tax'):
        tab = 'pricing'

    if request.method == 'POST':
        post_tab = request.POST.get('tab', 'pricing')
        action = request.POST.get('action', '')

        if post_tab == 'tax' and action == 'apply_common_tax':
            common_tax = _to_decimal(request.POST.get('common_tax_percent'))
            site_settings = SiteSettings.get_solo()
            site_settings.common_tax_percent = common_tax
            site_settings.save()
            Product.objects.update(tax_percent=common_tax)
            messages.success(request, f'Applied {common_tax}% inclusive tax to all products.')
            return redirect('/admin/billing/?tab=tax')

        product_id = request.POST.get('product_id')
        product = get_object_or_404(Product, id=product_id)

        if post_tab == 'pricing':
            product.cost_price = _to_decimal(request.POST.get('cost_price'))
            product.price = _to_decimal(request.POST.get('price'), product.price)
            dp = request.POST.get('discount_price', '').strip()
            product.discount_price = _to_decimal(dp) if dp else None
            messages.success(request, f'Updated pricing for {product.name}.')
        elif post_tab == 'tax':
            product.tax_percent = _to_decimal(request.POST.get('tax_percent'))
            messages.success(request, f'Updated tax rate for {product.name}.')

        product.save()
        return redirect(f'/admin/billing/?tab={post_tab}')

    products = Product.objects.select_related('category').all()
    site_settings = SiteSettings.get_solo()
    return render(request, 'admin_panel/billing.html', {
        'active_page': 'billing',
        'active_tab': tab,
        'products': products,
        'site_settings': site_settings,
        **_sidebar_counts(),
    })


# ─── 3c. Separate Packing Packages Page ──────────────────────────────
@staff_required
def admin_packing(request):
    if request.method == 'POST':
        action = request.POST.get('action', 'save')
        pkg_id = request.POST.get('package_id')

        if action == 'toggle' and pkg_id:
            pkg = get_object_or_404(PackingPackage, id=pkg_id)
            pkg.is_active = not pkg.is_active
            pkg.save()
            messages.success(request, f'Package "{pkg.name}" {"activated" if pkg.is_active else "paused"}.')
            return redirect('admin_packing')

        if action == 'delete' and pkg_id:
            pkg = get_object_or_404(PackingPackage, id=pkg_id)
            pkg.delete()
            messages.success(request, 'Packing package deleted.')
            return redirect('admin_packing')

        pkg = get_object_or_404(PackingPackage, id=pkg_id) if pkg_id else PackingPackage()
        pkg.name = request.POST.get('name', '').strip()
        pkg.bottles_per_package = max(1, int(request.POST.get('bottles_per_package') or 1))
        pkg.package_cost = _to_decimal(request.POST.get('package_cost'))
        pkg.is_active = request.POST.get('is_active') == 'on'
        pkg.save()
        messages.success(request, f'Saved packing package "{pkg.name}".')
        return redirect('admin_packing')

    from .postal_service import calculate_packing_breakdown
    sim_qty = max(1, int(request.GET.get('sim_qty') or 5))
    sim_cost, sim_summary = calculate_packing_breakdown(sim_qty)
    packages = PackingPackage.objects.all()
    return render(request, 'admin_panel/packing.html', {
        'active_page': 'packing',
        'packages': packages,
        'sim_qty': sim_qty,
        'sim_cost': sim_cost,
        'sim_summary': sim_summary,
        **_sidebar_counts(),
    })


# ─── 3d. Separate Shipping & India Post Directory Page ───────────────
@staff_required
def admin_shipping(request):
    if request.method == 'POST':
        action = request.POST.get('action', '')

        if action == 'bulk_state_district':
            target_state = request.POST.get('target_state', '').strip()
            target_district = request.POST.get('target_district', '').strip()
            is_avail = request.POST.get('is_available') == '1'
            ship_cost = _to_decimal(request.POST.get('shipping_cost'), Decimal('49'))
            est_days = request.POST.get('estimated_days', '2-4 business days').strip() or '2-4 business days'

            qs = IndiaPostPincode.objects.all()
            if target_state:
                qs = qs.filter(state__iexact=target_state)
            if target_district:
                qs = qs.filter(district__iexact=target_district)
            updated = qs.update(is_available=is_avail, shipping_cost=ship_cost, estimated_days=est_days)
            messages.success(request, f'Updated {updated} India Post pincodes ({target_state or "All States"}{" / " + target_district if target_district else ""}).')
            return redirect(f'/admin/shipping/?state={target_state}&district={target_district}')

        if action == 'update_single':
            pin_id = request.POST.get('pin_id')
            obj = get_object_or_404(IndiaPostPincode, id=pin_id)
            obj.shipping_cost = _to_decimal(request.POST.get('shipping_cost'), obj.shipping_cost)
            obj.estimated_days = request.POST.get('estimated_days', obj.estimated_days).strip()
            obj.is_available = request.POST.get('is_available') == 'on'
            obj.save()
            messages.success(request, f'Updated pincode {obj.pincode}.')
            return redirect(request.META.get('HTTP_REFERER', '/admin/shipping/'))

        if action == 'import_csv' and request.FILES.get('csv_file'):
            import io
            from .management.commands.load_india_post_directory import import_india_post_csv
            site = SiteSettings.get_solo()
            local_states = {s.strip().lower() for s in site.shipping_local_states.split(',') if s.strip()}
            IndiaPostPincode.objects.all().delete()
            text_stream = io.TextIOWrapper(request.FILES['csv_file'].file, encoding='utf-8-sig', errors='replace')
            loaded = import_india_post_csv(text_stream, site.shipping_local_rate, site.shipping_other_rate, local_states)
            messages.success(request, f'Imported {loaded} India Post pincodes from data.gov.in CSV.')
            return redirect('admin_shipping')

    selected_state = request.GET.get('state', '').strip()
    selected_district = request.GET.get('district', '').strip()
    q = request.GET.get('q', '').strip()

    states = list(IndiaPostPincode.objects.values_list('state', flat=True).distinct().order_by('state'))
    districts_qs = IndiaPostPincode.objects.all()
    if selected_state:
        districts_qs = districts_qs.filter(state=selected_state)
    districts = list(districts_qs.values_list('district', flat=True).distinct().order_by('district'))

    # Collect all deliverable PIN codes configured across products
    deliverable_pins = set()
    for p in Product.objects.all():
        deliverable_pins.update(p.pincode_list)

    if deliverable_pins:
        rows = IndiaPostPincode.objects.filter(is_available=True, pincode__in=deliverable_pins)
    else:
        rows = IndiaPostPincode.objects.none()

    if selected_state:
        rows = rows.filter(state=selected_state)
    if selected_district:
        rows = rows.filter(district=selected_district)
    if q:
        rows = rows.filter(Q(pincode__icontains=q) | Q(office_name__icontains=q) | Q(district__icontains=q))

    return render(request, 'admin_panel/shipping.html', {
        'active_page': 'shipping',
        'states': states,
        'districts': districts,
        'selected_state': selected_state,
        'selected_district': selected_district,
        'q': q,
        'total_records': IndiaPostPincode.objects.count(),
        'available_records': IndiaPostPincode.objects.filter(is_available=True).count(),
        'rows': rows[:100],
        'products': Product.objects.select_related('category').all(),
        **_sidebar_counts(),
    })


@staff_required
@require_POST
def admin_product_pincodes(request, product_id):
    import re
    product = get_object_or_404(Product, id=product_id)
    raw = request.POST.get('available_pincodes', '')
    pins = sorted(set(re.findall(r'\b\d{6}\b', raw)))
    product.available_pincodes = ', '.join(pins)
    product.save()
    if pins:
        messages.success(request, f'Saved {len(pins)} deliverable PIN codes for {product.name}.')
    else:
        messages.warning(request, f'Cleared deliverable PIN codes for {product.name} (0 PINs — not deliverable).')
    return redirect(request.META.get('HTTP_REFERER', '/admin/shipping/'))


@staff_required
def admin_district_pincodes(request):
    from django.http import JsonResponse
    state = request.GET.get('state', '').strip()
    district = request.GET.get('district', '').strip()
    qs = IndiaPostPincode.objects.all()
    if state:
        qs = qs.filter(state__iexact=state)
    districts = list(qs.values_list('district', flat=True).distinct().order_by('district'))
    if district:
        qs = qs.filter(district__iexact=district)
    pincodes = list(qs.values_list('pincode', flat=True).distinct().order_by('pincode'))
    return JsonResponse({'districts': districts, 'pincodes': pincodes})


# ─── 4. Customer Orders ───────────────────────────────────────────────
@staff_required
def admin_orders(request):
    if request.method == 'POST':
        order_id = request.POST.get('order_id')
        new_status = request.POST.get('status')
        order = get_object_or_404(Order, id=order_id)
        if new_status in dict(Order.STATUS_CHOICES):
            order.status = new_status
            order.save()
            messages.success(request, f'Order #{order.order_number} updated to {order.get_status_display()}.')
        return redirect('admin_orders')

    status_filter = request.GET.get('status', '').strip()
    q = request.GET.get('q', '').strip()
    orders = Order.objects.prefetch_related('items').all()
    if status_filter:
        orders = orders.filter(status=status_filter)
    if q:
        orders = orders.filter(
            Q(order_number__icontains=q) |
            Q(full_name__icontains=q) |
            Q(email__icontains=q) |
            Q(phone__icontains=q)
        )

    return render(request, 'admin_panel/orders.html', {
        'active_page': 'orders',
        'orders': orders,
        'status_choices': Order.STATUS_CHOICES,
        'status_filter': status_filter,
        'q': q,
        **_sidebar_counts(),
    })


@staff_required
def admin_order_detail(request, order_number):
    order = get_object_or_404(Order, order_number=order_number)
    if request.method == 'POST':
        new_status = request.POST.get('status')
        if new_status in dict(Order.STATUS_CHOICES):
            order.status = new_status
            order.save()
            messages.success(request, f'Order #{order.order_number} updated to {order.get_status_display()}.')
        return redirect('admin_order_detail', order_number=order.order_number)

    items = order.items.select_related('product', 'product__category').all()
    items_subtotal = sum(item.subtotal for item in items)
    total_gst = sum(float(item.product.tax_amount) * item.quantity for item in items if item.product)
    logistics_total = max(0, float(order.total) - float(items_subtotal))
    return render(request, 'admin_panel/order_detail.html', {
        'active_page': 'orders',
        'order': order,
        'items': items,
        'items_subtotal': items_subtotal,
        'total_gst': total_gst,
        'logistics_total': logistics_total,
        'status_choices': Order.STATUS_CHOICES,
        **_sidebar_counts(),
    })


# ─── 5. Offers ────────────────────────────────────────────────────────
@staff_required
def admin_offers(request):
    if request.method == 'POST':
        offer_id = request.POST.get('offer_id')
        action = request.POST.get('action', 'save')

        if action == 'toggle' and offer_id:
            offer = get_object_or_404(Offer, id=offer_id)
            offer.is_active = not offer.is_active
            offer.save()
            messages.success(request, f'Offer "{offer.title}" {"activated" if offer.is_active else "paused"}.')
            return redirect('admin_offers')

        if action == 'delete' and offer_id:
            offer = get_object_or_404(Offer, id=offer_id)
            offer.delete()
            messages.success(request, 'Offer deleted.')
            return redirect('admin_offers')

        offer = get_object_or_404(Offer, id=offer_id) if offer_id else Offer()
        offer.title = request.POST.get('title', '').strip()
        offer.offer_type = request.POST.get('offer_type', 'coupon')
        offer.code = request.POST.get('code', '').strip().upper()
        offer.discount_type = request.POST.get('discount_type', 'percent')
        offer.discount_value = _to_decimal(request.POST.get('discount_value'), Decimal('10'))
        offer.min_order_amount = _to_decimal(request.POST.get('min_order_amount'))
        offer.description = request.POST.get('description', '').strip()
        offer.valid_from = request.POST.get('valid_from') or None
        offer.valid_until = request.POST.get('valid_until') or None
        offer.is_active = request.POST.get('is_active') == 'on'
        offer.save()

        target_scope = request.POST.get('target_scope', 'all')
        if target_scope == 'categories':
            offer.applicable_categories.set(request.POST.getlist('applicable_categories'))
            offer.applicable_products.clear()
        elif target_scope == 'products':
            offer.applicable_products.set(request.POST.getlist('applicable_products'))
            offer.applicable_categories.clear()
        else:
            offer.applicable_categories.clear()
            offer.applicable_products.clear()

        messages.success(request, f'Offer "{offer.title}" saved.')
        return redirect('admin_offers')

    offers = Offer.objects.prefetch_related('applicable_categories', 'applicable_products').all()
    offer_groups = [
        {
            'type': 'first_order',
            'label': 'First Order Offers',
            'singular': 'First Order Offer',
            'icon': 'bi-stars',
            'items': offers.filter(offer_type='first_order'),
        },
        {
            'type': 'coupon',
            'label': 'Coupon Code Offers',
            'singular': 'Coupon Code Offer',
            'icon': 'bi-ticket-perforated',
            'items': offers.filter(offer_type='coupon'),
        },
        {
            'type': 'combo',
            'label': 'Combo Offers',
            'singular': 'Combo Offer',
            'icon': 'bi-boxes',
            'items': offers.filter(offer_type='combo'),
        },
        {
            'type': 'seasonal',
            'label': 'Seasonal Offers',
            'singular': 'Seasonal Offer',
            'icon': 'bi-calendar-event',
            'items': offers.filter(offer_type='seasonal'),
        },
    ]
    return render(request, 'admin_panel/offers.html', {
        'active_page': 'offers',
        'offers': offers,
        'offer_groups': offer_groups,
        'offer_types': Offer.OFFER_TYPE_CHOICES,
        'discount_types': Offer.DISCOUNT_TYPE_CHOICES,
        'all_categories': Category.objects.all(),
        'all_products': Product.objects.select_related('category').all(),
        'active_count': offers.filter(is_active=True).count(),
        'total_uses': offers.aggregate(s=Sum('usage_count'))['s'] or 0,
        **_sidebar_counts(),
    })


# ─── 5b. Banners & Announcement Bar ──────────────────────────────────
def _ensure_default_banners():
    if not HeroBanner.objects.exists():
        HeroBanner.objects.bulk_create([
            HeroBanner(
                title='Promotional Banner 1',
                static_pc_path='images/banners/com-herobanner1.png',
                static_mobile_path='images/banners/mobile-herobanner1.png',
                link_url='/shop/',
                display_order=1,
            ),
            HeroBanner(
                title='Promotional Banner 2',
                static_pc_path='images/banners/com-herobanner2.png',
                static_mobile_path='images/banners/mobile-herobanner2.png',
                link_url='/shop/',
                display_order=2,
            ),
            HeroBanner(
                title='Janatha Rose Syrup Banner',
                static_pc_path='images/banners/com-herobanner3.png',
                static_mobile_path='images/banners/mobile-herobanner3.jpg',
                link_url='/shop/',
                display_order=3,
            ),
            HeroBanner(
                title='Janatha Nannari Syrup Banner',
                static_pc_path='images/banners/com-herobanner4.png',
                static_mobile_path='images/banners/mobile-herobanner4.jpg',
                link_url='/shop/',
                display_order=4,
            ),
        ])


@staff_required
def admin_banners(request):
    _ensure_default_banners()
    site_settings = SiteSettings.get_solo()

    if request.method == 'POST':
        action = request.POST.get('action', '')

        if action == 'save_announcement':
            site_settings.announcement_text = request.POST.get('announcement_text', '').strip()
            site_settings.announcement_bg_color = request.POST.get('announcement_bg_color', '#D41920').strip() or '#D41920'
            site_settings.announcement_active = request.POST.get('announcement_active') == 'on'
            site_settings.save()
            messages.success(request, 'Announcement bar updated.')
            return redirect('admin_banners')

        banner_id = request.POST.get('banner_id')
        if action == 'toggle' and banner_id:
            b = get_object_or_404(HeroBanner, id=banner_id)
            b.is_active = not b.is_active
            b.save()
            messages.success(request, f'Banner "{b.title}" {"activated" if b.is_active else "paused"}.')
            return redirect('admin_banners')

        if action == 'delete' and banner_id:
            b = get_object_or_404(HeroBanner, id=banner_id)
            b.delete()
            messages.success(request, 'Banner deleted.')
            return redirect('admin_banners')

        b = get_object_or_404(HeroBanner, id=banner_id) if banner_id else HeroBanner()
        b.title = request.POST.get('title', '').strip() or 'Promotional Banner'
        b.link_url = request.POST.get('link_url', '').strip() or '/shop/'
        b.display_order = max(0, int(request.POST.get('display_order') or 0))
        b.is_active = request.POST.get('is_active') == 'on'
        if request.FILES.get('pc_image'):
            b.pc_image = request.FILES['pc_image']
        if request.FILES.get('mobile_image'):
            b.mobile_image = request.FILES['mobile_image']
        b.save()
        messages.success(request, f'Saved banner "{b.title}".')
        return redirect('admin_banners')

    banners = HeroBanner.objects.all()
    return render(request, 'admin_panel/banners.html', {
        'active_page': 'banners',
        'site_settings': site_settings,
        'banners': banners,
        **_sidebar_counts(),
    })


# ─── 5c. Recipes (Blog) Management ──────────────────────────────────
@staff_required
def admin_recipes(request):
    if request.method == 'POST':
        action = request.POST.get('action', 'save')
        recipe_id = request.POST.get('recipe_id')

        if action == 'toggle' and recipe_id:
            rec = get_object_or_404(Recipe, id=recipe_id)
            rec.is_published = not rec.is_published
            rec.save()
            messages.success(request, f'Recipe "{rec.title}" {"published" if rec.is_published else "moved to draft"}.')
            return redirect('admin_recipes')

        if action == 'delete' and recipe_id:
            rec = get_object_or_404(Recipe, id=recipe_id)
            rec.delete()
            messages.success(request, 'Recipe deleted.')
            return redirect('admin_recipes')

        rec = get_object_or_404(Recipe, id=recipe_id) if recipe_id else Recipe()
        rec.title = request.POST.get('title', '').strip()
        rec.description = request.POST.get('description', '').strip()
        rec.is_published = request.POST.get('is_published') == 'on'
        if request.FILES.get('image'):
            rec.image = request.FILES['image']
        rec.save()
        rec.products_used.set(request.POST.getlist('products_used'))
        messages.success(request, f'Saved recipe "{rec.title}".')
        return redirect('admin_recipes')

    recipes = Recipe.objects.prefetch_related('products_used').all()
    return render(request, 'admin_panel/recipes.html', {
        'active_page': 'recipes',
        'recipes': recipes,
        'all_products': Product.objects.select_related('category').all(),
        **_sidebar_counts(),
    })


# ─── 6. Details & Messages (Subpages: Messages, About, Contact, YouTube) ──
@staff_required
def admin_details_messages(request):
    site_settings = SiteSettings.get_solo()
    tab = request.GET.get('tab', 'messages')
    if tab not in ('messages', 'about', 'contact', 'youtube'):
        tab = 'messages'

    if request.method == 'POST':
        action = request.POST.get('action', '')
        post_tab = request.POST.get('tab', tab)

        if action == 'save_about':
            site_settings.about_title = request.POST.get('about_title', '').strip()
            site_settings.about_subtitle = request.POST.get('about_subtitle', '').strip()
            site_settings.about_content = request.POST.get('about_content', '').strip()
            site_settings.save()
            messages.success(request, 'About Us details updated.')
            return redirect('/admin/messages/?tab=about')

        if action == 'save_contact':
            site_settings.contact_address = request.POST.get('contact_address', '').strip()
            site_settings.contact_phone = request.POST.get('contact_phone', '').strip()
            site_settings.contact_email = request.POST.get('contact_email', '').strip()
            site_settings.contact_hours = request.POST.get('contact_hours', '').strip()
            site_settings.save()
            messages.success(request, 'Contact details updated.')
            return redirect('/admin/messages/?tab=contact')

        if action == 'save_youtube':
            site_settings.youtube_video_title = request.POST.get('youtube_video_title', '').strip()
            site_settings.youtube_video_url = request.POST.get('youtube_video_url', '').strip()
            site_settings.save()
            messages.success(request, 'Frontside YouTube Video Player updated.')
            return redirect('/admin/messages/?tab=youtube')

        if action == 'toggle_read':
            msg = get_object_or_404(ContactMessage, id=request.POST.get('message_id'))
            msg.is_read = not msg.is_read
            msg.save()
            messages.success(request, 'Message status updated.')
        elif action == 'delete_message':
            msg = get_object_or_404(ContactMessage, id=request.POST.get('message_id'))
            msg.delete()
            messages.success(request, 'Message deleted.')
        return redirect(f'/admin/messages/?tab={post_tab}')

    contact_messages = ContactMessage.objects.all()
    subscribers = NewsletterSubscriber.objects.all().order_by('-subscribed_at')[:30]
    return render(request, 'admin_panel/details_messages.html', {
        'active_page': 'messages',
        'active_tab': tab,
        'site_settings': site_settings,
        'contact_messages': contact_messages,
        'unread_count': contact_messages.filter(is_read=False).count(),
        'subscribers': subscribers,
        **_sidebar_counts(),
    })


# ─── 7. Users & Visitors ──────────────────────────────────────────────
@staff_required
def admin_users_visitors(request):
    users = (
        User.objects.annotate(
            order_count=Count('orders'),
            total_spent=Sum('orders__total'),
        )
        .order_by('-date_joined')
    )
    visitors = VisitorLog.objects.select_related('user').all()[:100]
    total_visits = VisitorLog.objects.aggregate(s=Sum('view_count'))['s'] or 0
    unique_ips = VisitorLog.objects.values('ip_address').distinct().count()
    today_visits = VisitorLog.objects.filter(visit_date=timezone.localdate()).count()
    top_pages = (
        VisitorLog.objects.values('path')
        .annotate(hits=Count('id'))
        .order_by('-hits')[:8]
    )

    return render(request, 'admin_panel/users_visitors.html', {
        'active_page': 'users',
        'users': users,
        'visitors': visitors,
        'total_visits': total_visits,
        'unique_ips': unique_ips,
        'today_visits': today_visits,
        'top_pages': top_pages,
        **_sidebar_counts(),
    })


# ─── 8. Reports ───────────────────────────────────────────────────────
@staff_required
def admin_reports(request):
    start_date = request.GET.get('start_date', '').strip()
    end_date = request.GET.get('end_date', '').strip()
    status_filter = request.GET.get('status', '').strip()
    category_id = request.GET.get('category', '').strip()

    all_orders = Order.objects.all()
    overall_revenue = all_orders.exclude(status='cancelled').aggregate(s=Sum('total'))['s'] or Decimal('0')
    overall_orders = all_orders.count()

    filtered_orders = all_orders
    if start_date:
        filtered_orders = filtered_orders.filter(created_at__date__gte=start_date)
    if end_date:
        filtered_orders = filtered_orders.filter(created_at__date__lte=end_date)
    if status_filter:
        filtered_orders = filtered_orders.filter(status=status_filter)

    items_qs = OrderItem.objects.filter(order__in=filtered_orders.exclude(status='cancelled')).select_related('product', 'product__category')
    if category_id:
        items_qs = items_qs.filter(product__category_id=category_id)
        filtered_order_ids = items_qs.values_list('order_id', flat=True).distinct()
        filtered_orders = filtered_orders.filter(id__in=filtered_order_ids)

    filtered_revenue = filtered_orders.exclude(status='cancelled').aggregate(s=Sum('total'))['s'] or Decimal('0')
    filtered_count = filtered_orders.count()
    avg_order_value = round(filtered_revenue / filtered_count, 2) if filtered_count else Decimal('0')
    total_units = items_qs.aggregate(q=Sum('quantity'))['q'] or 0

    estimated_cost = Decimal('0')
    for item in items_qs:
        if item.product:
            estimated_cost += item.product.total_cost * item.quantity
    estimated_profit = filtered_revenue - estimated_cost

    status_breakdown = (
        filtered_orders.values('status')
        .annotate(count=Count('id'), revenue=Sum('total'))
        .order_by('-count')
    )
    payment_breakdown = (
        filtered_orders.values('payment_method')
        .annotate(count=Count('id'), revenue=Sum('total'))
        .order_by('-revenue')
    )
    product_breakdown = (
        items_qs.values('product_name')
        .annotate(units=Sum('quantity'), revenue=Sum('price'))
        .order_by('-units')[:10]
    )

    return render(request, 'admin_panel/reports.html', {
        'active_page': 'reports',
        'overall_revenue': overall_revenue,
        'overall_orders': overall_orders,
        'filtered_revenue': filtered_revenue,
        'filtered_count': filtered_count,
        'avg_order_value': avg_order_value,
        'total_units': total_units,
        'estimated_cost': estimated_cost,
        'estimated_profit': estimated_profit,
        'status_breakdown': status_breakdown,
        'payment_breakdown': payment_breakdown,
        'product_breakdown': product_breakdown,
        'categories': Category.objects.all(),
        'status_choices': Order.STATUS_CHOICES,
        'start_date': start_date,
        'end_date': end_date,
        'status_filter': status_filter,
        'category_id': category_id,
        **_sidebar_counts(),
    })


@staff_required
def admin_export_csv(request):
    import csv
    from django.http import HttpResponse
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="janatha_orders_report.csv"'
    writer = csv.writer(response)
    writer.writerow(['Order Number', 'Customer', 'Email', 'Phone', 'Total (INR)', 'Payment', 'Status', 'Date'])
    for o in Order.objects.all():
        writer.writerow([
            o.order_number, o.full_name, o.email, o.phone,
            o.total, o.get_payment_method_display(), o.get_status_display(),
            o.created_at.strftime('%Y-%m-%d %H:%M'),
        ])
    return response
