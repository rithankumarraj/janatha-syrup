from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.db.models import Q

from .models import Category, Product, Order, OrderItem, Review, NewsletterSubscriber, HeroBanner, CustomerProfile, CustomerAddress, Recipe
from .forms import (
    CustomerRegistrationForm, LoginForm, ReviewForm,
    ContactForm, CheckoutForm, NewsletterForm
)


# ─── Home Page ────────────────────────────────────────────────────────
def home(request):
    from .admin_views import _ensure_default_banners
    _ensure_default_banners()
    featured_products = Product.objects.filter(featured=True, in_stock=True)[:8]
    categories = Category.objects.all()
    banners = HeroBanner.objects.filter(is_active=True)
    return render(request, 'home.html', {
        'featured_products': featured_products,
        'categories': categories,
        'banners': banners,
    })


# ─── Shop / Products Listing ─────────────────────────────────────────
def shop(request):
    products = Product.objects.filter(in_stock=True)
    categories = Category.objects.all()

    # Filter by category
    category_slug = request.GET.get('category')
    active_category = None
    if category_slug:
        active_category = get_object_or_404(Category, slug=category_slug)
        products = products.filter(category=active_category)

    # Search
    query = request.GET.get('q')
    if query:
        products = products.filter(
            Q(name__icontains=query) | Q(description__icontains=query)
        )

    # Sort
    sort = request.GET.get('sort', 'newest')
    if sort == 'price_low':
        products = products.order_by('price')
    elif sort == 'price_high':
        products = products.order_by('-price')
    elif sort == 'name':
        products = products.order_by('name')
    else:
        products = products.order_by('-created_at')

    return render(request, 'shop.html', {
        'products': products,
        'categories': categories,
        'active_category': active_category,
        'query': query or '',
        'sort': sort,
    })


# ─── Product Detail ──────────────────────────────────────────────────
def product_detail(request, slug):
    product = get_object_or_404(Product, slug=slug)
    reviews = product.reviews.all()
    related_products = Product.objects.filter(
        category=product.category, in_stock=True
    ).exclude(id=product.id)[:4]

    review_form = ReviewForm()

    # Handle review submission
    if request.method == 'POST' and request.user.is_authenticated:
        review_form = ReviewForm(request.POST)
        if review_form.is_valid():
            # Check if user already reviewed
            if Review.objects.filter(product=product, user=request.user).exists():
                messages.warning(request, 'You have already reviewed this product.')
            else:
                review = review_form.save(commit=False)
                review.product = product
                review.user = request.user
                review.save()
                messages.success(request, 'Your review has been submitted!')
                return redirect('product_detail', slug=slug)

    return render(request, 'product_detail.html', {
        'product': product,
        'reviews': reviews,
        'related_products': related_products,
        'review_form': review_form,
    })


# ─── Cart ─────────────────────────────────────────────────────────────
def cart(request):
    cart_data = request.session.get('cart', {})
    cart_items = []
    total = 0

    for product_id, item in cart_data.items():
        try:
            product = Product.objects.get(id=product_id)
            quantity = item.get('quantity', 1)
            subtotal = float(product.effective_price) * quantity
            total += subtotal
            cart_items.append({
                'product': product,
                'quantity': quantity,
                'subtotal': subtotal,
            })
        except Product.DoesNotExist:
            pass

    shipping = 0 if total >= 500 else 49
    grand_total = total + shipping

    return render(request, 'cart.html', {
        'cart_items': cart_items,
        'total': total,
        'shipping': shipping,
        'grand_total': grand_total,
    })


def add_to_cart(request, product_id):
    """Add a product to the session cart."""
    product = get_object_or_404(Product, id=product_id, in_stock=True)
    cart = request.session.get('cart', {})
    product_key = str(product_id)
    quantity = int(request.POST.get('quantity', 1))

    if product_key in cart:
        cart[product_key]['quantity'] += quantity
    else:
        cart[product_key] = {'quantity': quantity}

    request.session['cart'] = cart
    request.session.modified = True

    if request.POST.get('buy_now') == '1':
        return redirect('checkout')

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        cart_count = sum(item.get('quantity', 0) for item in cart.values())
        return JsonResponse({
            'success': True,
            'message': f'{product.name} added to cart!',
            'cart_count': cart_count,
        })

    messages.success(request, f'{product.name} added to cart!')
    return redirect(request.META.get('HTTP_REFERER', 'shop'))


def update_cart(request, product_id):
    """Update quantity of a cart item."""
    cart = request.session.get('cart', {})
    product_key = str(product_id)
    quantity = int(request.POST.get('quantity', 1))

    if product_key in cart:
        if quantity > 0:
            cart[product_key]['quantity'] = quantity
        else:
            del cart[product_key]

    request.session['cart'] = cart
    request.session.modified = True
    return redirect('cart')


def remove_from_cart(request, product_id):
    """Remove a product from the cart."""
    cart = request.session.get('cart', {})
    product_key = str(product_id)

    if product_key in cart:
        del cart[product_key]

    request.session['cart'] = cart
    request.session.modified = True

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        cart_count = sum(item.get('quantity', 0) for item in cart.values())
        return JsonResponse({
            'success': True,
            'message': 'Item removed from cart.',
            'cart_count': cart_count,
        })

    return redirect('cart')


# ─── Wishlist ─────────────────────────────────────────────────────────
def wishlist(request):
    """Display wishlisted products."""
    wishlist_ids = request.session.get('wishlist', [])
    products = Product.objects.filter(id__in=wishlist_ids)
    return render(request, 'wishlist.html', {'products': products})


@require_POST
def toggle_wishlist(request, product_id):
    """Toggle a product in the session wishlist."""
    get_object_or_404(Product, id=product_id)
    wishlist_ids = request.session.get('wishlist', [])
    if product_id in wishlist_ids:
        wishlist_ids.remove(product_id)
        in_wishlist = False
    else:
        wishlist_ids.append(product_id)
        in_wishlist = True

    request.session['wishlist'] = wishlist_ids
    request.session.modified = True

    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({
            'success': True,
            'in_wishlist': in_wishlist,
            'wishlist_count': len(wishlist_ids),
        })

    return redirect(request.META.get('HTTP_REFERER', 'shop'))

    messages.success(request, 'Item removed from cart.')
    return redirect('cart')


# ─── Checkout ─────────────────────────────────────────────────────────
def checkout(request):
    cart_data = request.session.get('cart', {})
    if not cart_data:
        messages.warning(request, 'Your cart is empty.')
        return redirect('shop')

    # Build cart items for display
    cart_items = []
    total = 0
    for product_id, item in cart_data.items():
        try:
            product = Product.objects.get(id=product_id)
            quantity = item.get('quantity', 1)
            subtotal = float(product.effective_price) * quantity
            total += subtotal
            cart_items.append({
                'product': product,
                'quantity': quantity,
                'subtotal': subtotal,
            })
        except Product.DoesNotExist:
            pass

    total_qty = sum(i['quantity'] for i in cart_items)
    from .postal_service import calculate_packing_breakdown, calculate_shipping_and_packing
    from .models import SiteSettings, IndiaPostPincode
    site_settings = SiteSettings.get_solo()
    packing_cost_dec, packing_summary = calculate_packing_breakdown(total_qty, site_settings)
    packing_cost = float(packing_cost_dec)
    shipping = float(site_settings.shipping_local_rate)
    grand_total = total + shipping + packing_cost

    # Pre-fill form for logged-in users
    initial_data = {}
    saved_addresses = []
    if request.user.is_authenticated:
        saved_addresses = list(request.user.addresses.all())
        default_addr = next((a for a in saved_addresses if a.is_default), saved_addresses[0] if saved_addresses else None)
        prof = getattr(request.user, 'customer_profile', None)
        if default_addr:
            initial_data = {
                'full_name': default_addr.full_name,
                'email': request.user.email,
                'phone': default_addr.phone,
                'address': default_addr.address,
                'city': default_addr.city,
                'state': default_addr.state,
                'pincode': default_addr.pincode,
            }
        else:
            initial_data = {
                'full_name': f'{request.user.first_name} {request.user.last_name}'.strip(),
                'email': request.user.email,
                'phone': prof.phone if prof else '',
                'address': prof.address if prof else '',
                'city': prof.city if prof else '',
                'state': prof.state if prof else '',
                'pincode': prof.pincode if prof else '',
            }

    form = CheckoutForm(initial=initial_data)

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid():
            pin_info = calculate_shipping_and_packing(
                form.cleaned_data.get('pincode', ''),
                quantity=total_qty,
                state_hint=form.cleaned_data.get('state', ''),
            )
            if not pin_info.get('available', True):
                messages.error(request, pin_info.get('message', 'Delivery unavailable for this PIN code.'))
                return render(request, 'checkout.html', {
                    'form': form,
                    'cart_items': cart_items,
                    'total': total,
                    'total_qty': total_qty,
                    'shipping': shipping,
                    'packing_cost': packing_cost,
                    'packing_summary': packing_summary,
                    'grand_total': grand_total,
                })
            # Verify entered state & district against India Post DB if record exists
            pin_code = form.cleaned_data.get('pincode', '').strip()
            db_pin = IndiaPostPincode.objects.filter(pincode=pin_code).first()
            entered_state = form.cleaned_data.get('state', '').strip()
            entered_city = form.cleaned_data.get('city', '').strip()
            if db_pin and entered_state and db_pin.state.lower() != entered_state.lower():
                messages.error(request, f'Address verification failed: PIN code {pin_code} belongs to {db_pin.state}, not {entered_state}.')
                return render(request, 'checkout.html', {
                    'form': form,
                    'cart_items': cart_items,
                    'saved_addresses': saved_addresses,
                    'total': total,
                    'total_qty': total_qty,
                    'shipping': shipping,
                    'packing_cost': packing_cost,
                    'packing_summary': packing_summary,
                    'grand_total': grand_total,
                })
            if db_pin and entered_city and db_pin.district.lower() != entered_city.lower():
                messages.error(request, f'Address verification failed: PIN code {pin_code} belongs to {db_pin.district} district, not {entered_city}.')
                return render(request, 'checkout.html', {
                    'form': form,
                    'cart_items': cart_items,
                    'saved_addresses': saved_addresses,
                    'total': total,
                    'total_qty': total_qty,
                    'shipping': shipping,
                    'packing_cost': packing_cost,
                    'packing_summary': packing_summary,
                    'grand_total': grand_total,
                })
            undeliverable = [ci['product'].name for ci in cart_items if not ci['product'].is_deliverable_to(pin_code)]
            if undeliverable:
                messages.error(request, f'Sorry, {", ".join(undeliverable)} cannot be delivered to PIN code {pin_code}.')
                return render(request, 'checkout.html', {
                    'form': form,
                    'cart_items': cart_items,
                    'total': total,
                    'total_qty': total_qty,
                    'shipping': shipping,
                    'packing_cost': packing_cost,
                    'packing_summary': packing_summary,
                    'grand_total': grand_total,
                })
            final_shipping = float(pin_info.get('shipping_cost', shipping))
            final_packing = float(pin_info.get('packing_cost', packing_cost))
            final_total = total + final_shipping + final_packing
            lat_val = request.POST.get('latitude', '').strip() or None
            lng_val = request.POST.get('longitude', '').strip() or None

            # Auto-create or update User & CustomerProfile from checkout info
            from django.contrib.auth.models import User
            import random
            import string

            full_name = form.cleaned_data.get('full_name', '').strip()
            email = form.cleaned_data.get('email', '').strip().lower()
            phone = form.cleaned_data.get('phone', '').strip()
            address = form.cleaned_data.get('address', '').strip()
            city = form.cleaned_data.get('city', '').strip()
            state = form.cleaned_data.get('state', '').strip()

            name_parts = full_name.split(None, 1)
            first_name = name_parts[0] if name_parts else ''
            last_name = name_parts[1] if len(name_parts) > 1 else ''

            if request.user.is_authenticated:
                user = request.user
                if email and not user.email:
                    user.email = email
                if first_name and not user.first_name:
                    user.first_name = first_name
                    user.last_name = last_name
                user.save()
            else:
                user = User.objects.filter(email__iexact=email).first()
                if not user:
                    base_uname = (email.split('@')[0] if '@' in email else phone)[:20] or 'customer'
                    base_uname = ''.join(ch for ch in base_uname if ch.isalnum() or ch in '_-') or 'customer'
                    uname = base_uname
                    counter = 1
                    while User.objects.filter(username=uname).exists():
                        uname = f'{base_uname}{counter}'
                        counter += 1
                    user = User.objects.create_user(
                        username=uname,
                        email=email,
                        first_name=first_name,
                        last_name=last_name,
                    )
                    user.set_unusable_password()
                    user.save()

            profile, _ = CustomerProfile.objects.update_or_create(
                user=user,
                defaults={
                    'phone': phone,
                    'address': address,
                    'city': city,
                    'state': state,
                    'pincode': pin_code,
                },
            )

            # If already logged in and verified, place order directly
            if request.user.is_authenticated and profile.is_verified:
                order = form.save(commit=False)
                order.total = final_total
                order.user = user
                if lat_val and lng_val:
                    order.latitude = lat_val
                    order.longitude = lng_val
                order.save()
                for cart_item in cart_items:
                    OrderItem.objects.create(
                        order=order,
                        product=cart_item['product'],
                        product_name=cart_item['product'].name,
                        quantity=cart_item['quantity'],
                        price=cart_item['product'].effective_price,
                    )
                request.session['cart'] = {}
                request.session.modified = True
                messages.success(request, 'Your order has been placed successfully!')
                return redirect('order_confirmation', order_number=order.order_number)

            # Generate 6-digit OTP for verification
            otp = ''.join(random.choices(string.digits, k=6))
            profile.otp_code = otp
            profile.save(update_fields=['otp_code'])

            request.session['pending_checkout'] = {
                'user_id': user.id,
                'final_total': final_total,
                'form_data': {
                    'full_name': full_name,
                    'email': email,
                    'phone': phone,
                    'address': address,
                    'city': city,
                    'state': state,
                    'pincode': pin_code,
                    'payment_method': form.cleaned_data.get('payment_method', 'cod'),
                    'notes': form.cleaned_data.get('notes', ''),
                    'latitude': lat_val,
                    'longitude': lng_val,
                },
            }
            request.session.modified = True
            return redirect('verify_checkout_otp')

    return render(request, 'checkout.html', {
        'form': form,
        'cart_items': cart_items,
        'saved_addresses': saved_addresses,
        'total': total,
        'total_qty': total_qty,
        'shipping': shipping,
        'packing_cost': packing_cost,
        'packing_summary': packing_summary,
        'grand_total': grand_total,
    })


def verify_checkout_otp(request):
    """Verify 6-digit OTP to activate CustomerProfile and place the order."""
    pending = request.session.get('pending_checkout')
    cart_data = request.session.get('cart', {})
    if not pending or not cart_data:
        messages.warning(request, 'No pending order found. Please complete checkout first.')
        return redirect('checkout')

    from django.contrib.auth.models import User
    import random
    import string

    user = get_object_or_404(User, id=pending['user_id'])
    profile = get_object_or_404(CustomerProfile, user=user)

    if request.method == 'POST':
        if request.POST.get('action') == 'resend':
            otp = ''.join(random.choices(string.digits, k=6))
            profile.otp_code = otp
            profile.save(update_fields=['otp_code'])
            messages.info(request, 'A new verification OTP has been generated.')
            return redirect('verify_checkout_otp')

        entered_otp = request.POST.get('otp', '').strip()
        if entered_otp and entered_otp == profile.otp_code:
            profile.is_verified = True
            profile.otp_code = ''
            profile.save(update_fields=['is_verified', 'otp_code'])

            login(request, user, backend='django.contrib.auth.backends.ModelBackend')

            fd = pending['form_data']
            order = Order.objects.create(
                user=user,
                full_name=fd['full_name'],
                email=fd['email'],
                phone=fd['phone'],
                address=fd['address'],
                city=fd['city'],
                state=fd['state'],
                pincode=fd['pincode'],
                total=pending['final_total'],
                payment_method=fd['payment_method'],
                notes=fd['notes'],
                latitude=fd.get('latitude'),
                longitude=fd.get('longitude'),
            )
            for product_id, item in cart_data.items():
                try:
                    product = Product.objects.get(id=product_id)
                    OrderItem.objects.create(
                        order=order,
                        product=product,
                        product_name=product.name,
                        quantity=item.get('quantity', 1),
                        price=product.effective_price,
                    )
                except Product.DoesNotExist:
                    pass

            request.session['cart'] = {}
            request.session.pop('pending_checkout', None)
            request.session.modified = True

            messages.success(request, 'Profile verified and order placed successfully!')
            return redirect('order_confirmation', order_number=order.order_number)

        messages.error(request, 'Invalid OTP code. Please check and try again.')

    return render(request, 'verify_otp.html', {
        'email': pending['form_data'].get('email'),
        'phone': pending['form_data'].get('phone'),
        'otp_preview': profile.otp_code,
        'final_total': pending['final_total'],
    })


def order_confirmation(request, order_number):
    order = get_object_or_404(Order, order_number=order_number)
    return render(request, 'order_confirmation.html', {'order': order})


@login_required
def order_bill(request, order_number):
    order = get_object_or_404(Order, order_number=order_number)
    if not request.user.is_staff and order.user != request.user:
        messages.error(request, 'You do not have permission to view this bill.')
        return redirect('profile')
    items = order.items.select_related('product').all()
    items_subtotal = sum(item.subtotal for item in items)
    logistics_total = max(0, float(order.total) - float(items_subtotal))
    return render(request, 'order_bill.html', {
        'order': order,
        'items': items,
        'items_subtotal': items_subtotal,
        'logistics_total': logistics_total,
    })


# ─── Auth ─────────────────────────────────────────────────────────────
def register_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    form = CustomerRegistrationForm()
    if request.method == 'POST':
        form = CustomerRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, f'Welcome to Janatha Syrup, {user.first_name}!')
            return redirect('home')

    return render(request, 'register.html', {'form': form})


def login_view(request):
    if request.user.is_authenticated:
        return redirect('home')

    form = LoginForm()
    otp_step = False
    otp_preview = ''
    identifier = request.session.get('login_otp_identifier', '')

    if request.method == 'POST':
        mode = request.POST.get('login_mode', 'password')

        if mode == 'send_otp':
            import random
            import string
            from django.contrib.auth.models import User
            identifier = request.POST.get('identifier', '').strip()
            user = User.objects.filter(email__iexact=identifier).first()
            if not user:
                prof = CustomerProfile.objects.filter(phone=identifier).select_related('user').first()
                user = prof.user if prof else None
            if not user:
                messages.error(request, 'No profile found with that email or phone number.')
            else:
                prof, _ = CustomerProfile.objects.get_or_create(user=user)
                otp = ''.join(random.choices(string.digits, k=6))
                prof.otp_code = otp
                prof.save(update_fields=['otp_code'])
                request.session['login_otp_user_id'] = user.id
                request.session['login_otp_identifier'] = identifier
                otp_step = True
                otp_preview = otp
        elif mode == 'verify_otp':
            from django.contrib.auth.models import User
            uid = request.session.get('login_otp_user_id')
            entered_otp = request.POST.get('otp', '').strip()
            user = User.objects.filter(id=uid).first() if uid else None
            prof = getattr(user, 'customer_profile', None) if user else None
            if prof and entered_otp and entered_otp == prof.otp_code:
                prof.is_verified = True
                prof.otp_code = ''
                prof.save(update_fields=['is_verified', 'otp_code'])
                request.session.pop('login_otp_user_id', None)
                request.session.pop('login_otp_identifier', None)
                login(request, user, backend='django.contrib.auth.backends.ModelBackend')
                messages.success(request, f'Welcome back, {user.first_name or user.username}!')
                return redirect(request.GET.get('next', 'profile'))
            otp_step = True
            otp_preview = prof.otp_code if prof else ''
            messages.error(request, 'Invalid OTP. Please try again.')
        else:
            form = LoginForm(request.POST)
            if form.is_valid():
                username = form.cleaned_data['username']
                password = form.cleaned_data['password']
                user = authenticate(request, username=username, password=password)
                if user:
                    login(request, user)
                    messages.success(request, f'Welcome back, {user.first_name or user.username}!')
                    next_url = request.GET.get('next', 'home')
                    return redirect(next_url)
                else:
                    messages.error(request, 'Invalid username or password.')

    return render(request, 'login.html', {
        'form': form,
        'otp_step': otp_step,
        'otp_preview': otp_preview,
        'identifier': identifier,
    })


def logout_view(request):
    logout(request)
    messages.success(request, 'You have been logged out.')
    return redirect('home')


@login_required
def profile(request):
    customer_profile = CustomerProfile.objects.filter(user=request.user).first()
    if customer_profile and customer_profile.address and not request.user.addresses.exists():
        CustomerAddress.objects.create(
            user=request.user,
            label='Home',
            full_name=f'{request.user.first_name} {request.user.last_name}'.strip() or request.user.username,
            phone=customer_profile.phone,
            address=customer_profile.address,
            city=customer_profile.city,
            state=customer_profile.state,
            pincode=customer_profile.pincode,
            is_default=True,
        )

    if request.method == 'POST':
        action = request.POST.get('action', '')
        addr_id = request.POST.get('address_id')

        if action == 'save_address':
            if addr_id:
                addr = get_object_or_404(CustomerAddress, id=addr_id, user=request.user)
            else:
                if request.user.addresses.count() >= 3:
                    messages.error(request, 'You can save a maximum of 3 addresses.')
                    return redirect('profile')
                addr = CustomerAddress(user=request.user)

            addr.label = request.POST.get('label', 'Home').strip() or 'Home'
            addr.full_name = request.POST.get('full_name', '').strip()
            addr.phone = request.POST.get('phone', '').strip()
            addr.address = request.POST.get('address', '').strip()
            addr.city = request.POST.get('city', '').strip()
            addr.state = request.POST.get('state', '').strip()
            addr.pincode = request.POST.get('pincode', '').strip()
            make_default = request.POST.get('is_default') == 'on' or not request.user.addresses.exclude(id=addr.id).exists()
            if make_default:
                request.user.addresses.update(is_default=False)
                addr.is_default = True
            addr.save()

            if addr.is_default and customer_profile:
                customer_profile.phone = addr.phone
                customer_profile.address = addr.address
                customer_profile.city = addr.city
                customer_profile.state = addr.state
                customer_profile.pincode = addr.pincode
                customer_profile.save()
            messages.success(request, f'Address "{addr.label}" saved.')
            return redirect('profile')

        if action == 'set_default' and addr_id:
            addr = get_object_or_404(CustomerAddress, id=addr_id, user=request.user)
            request.user.addresses.update(is_default=False)
            addr.is_default = True
            addr.save()
            if customer_profile:
                customer_profile.phone = addr.phone
                customer_profile.address = addr.address
                customer_profile.city = addr.city
                customer_profile.state = addr.state
                customer_profile.pincode = addr.pincode
                customer_profile.save()
            messages.success(request, f'"{addr.label}" set as default delivery address.')
            return redirect('profile')

        if action == 'delete_address' and addr_id:
            addr = get_object_or_404(CustomerAddress, id=addr_id, user=request.user)
            was_default = addr.is_default
            addr.delete()
            if was_default:
                first_left = request.user.addresses.first()
                if first_left:
                    first_left.is_default = True
                    first_left.save()
            messages.success(request, 'Address deleted.')
            return redirect('profile')

    status_filter = request.GET.get('status', '').strip()
    q = request.GET.get('q', '').strip()
    orders = Order.objects.filter(user=request.user).prefetch_related('items')
    if status_filter:
        orders = orders.filter(status=status_filter)
    if q:
        orders = orders.filter(
            Q(order_number__icontains=q) |
            Q(items__product_name__icontains=q)
        ).distinct()

    addresses = request.user.addresses.all()
    return render(request, 'profile.html', {
        'orders': orders,
        'total_orders_count': Order.objects.filter(user=request.user).count(),
        'customer_profile': customer_profile,
        'addresses': addresses,
        'status_choices': Order.STATUS_CHOICES,
        'status_filter': status_filter,
        'q': q,
    })


# ─── Recipes (Blog) ───────────────────────────────────────────────────
def recipes(request):
    recipe_list = Recipe.objects.filter(is_published=True).prefetch_related('products_used')
    return render(request, 'recipes.html', {'recipes': recipe_list})


def recipe_detail(request, slug):
    recipe = get_object_or_404(Recipe, slug=slug, is_published=True)
    products_used = recipe.products_used.all()
    other_recipes = Recipe.objects.filter(is_published=True).exclude(id=recipe.id)[:3]
    return render(request, 'recipe_detail.html', {
        'recipe': recipe,
        'products_used': products_used,
        'other_recipes': other_recipes,
    })


# ─── About & Contact ─────────────────────────────────────────────────
def about(request):
    return render(request, 'about.html')


def contact(request):
    form = ContactForm()
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Thank you for contacting us! We will get back to you soon.')
            return redirect('contact')

    return render(request, 'contact.html', {'form': form})


# ─── Newsletter ───────────────────────────────────────────────────────
@require_POST
def newsletter_subscribe(request):
    email = request.POST.get('email', '').strip()
    if email:
        obj, created = NewsletterSubscriber.objects.get_or_create(email=email)
        if created:
            msg = 'Thank you for subscribing to our newsletter!'
        else:
            msg = 'You are already subscribed.'

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'success': True, 'message': msg})
        messages.success(request, msg)

    return redirect(request.META.get('HTTP_REFERER', 'home'))


# ─── Pincode Availability Check (India Post + Custom Rules) ──────────
def check_pincode(request):
    """Check delivery availability, packing cost, and shipping cost for a pincode."""
    from django.urls import reverse
    from .postal_service import calculate_shipping_and_packing
    pincode = request.GET.get('pincode', '').strip()
    qty = int(request.GET.get('qty', 1) or 1)
    product_id = request.GET.get('product_id')
    check_cart = request.GET.get('check_cart') == '1'

    if not pincode or len(pincode) < 6 or not pincode.isdigit():
        return JsonResponse({'available': False, 'message': 'Please enter a valid 6-digit Indian PIN code.'})
    if product_id:
        prod = Product.objects.filter(id=product_id).first()
        if prod and not prod.is_deliverable_to(pincode):
            return JsonResponse({
                'available': False,
                'pincode': pincode,
                'message': f'Sorry, {prod.name} is not deliverable to PIN code {pincode}.',
            })

    data = calculate_shipping_and_packing(pincode, quantity=qty)

    if check_cart:
        cart_data = request.session.get('cart', {})
        unavailable_products = []
        for pid in cart_data.keys():
            prod = Product.objects.filter(id=pid).first()
            if prod and not prod.is_deliverable_to(pincode):
                unavailable_products.append({
                    'id': prod.id,
                    'name': prod.name,
                    'remove_url': reverse('remove_from_cart', args=[prod.id]),
                })
        data['unavailable_products'] = unavailable_products

    return JsonResponse(data)
