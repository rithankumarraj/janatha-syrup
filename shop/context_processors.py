from .models import Product, SiteSettings


def cart_context(request):
    """Make cart data and site settings available in all templates."""
    cart = request.session.get('cart', {})
    cart_count = sum(item.get('quantity', 0) for item in cart.values())
    cart_total = 0

    for product_id, item in cart.items():
        try:
            product = Product.objects.get(id=product_id)
            price = float(product.effective_price)
            cart_total += price * item.get('quantity', 0)
        except Product.DoesNotExist:
            pass

    try:
        site_settings = SiteSettings.get_solo()
    except Exception:
        site_settings = None

    wishlist_ids = request.session.get('wishlist', [])

    return {
        'cart_count': cart_count,
        'cart_total': cart_total,
        'wishlist_ids': wishlist_ids,
        'wishlist_count': len(wishlist_ids),
        'site_settings': site_settings,
    }
