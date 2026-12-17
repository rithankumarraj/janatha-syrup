import json
import math
import urllib.request
import urllib.error
from decimal import Decimal
from .models import SiteSettings, PackingPackage, IndiaPostPincode


def lookup_indian_pincode(pincode):
    """
    Query the official India Post PIN code API (api.postalpincode.in).
    Returns a dict with status, post_office, district, state, country, and offices list.
    """
    pin = str(pincode or '').strip()
    if not pin.isdigit() or len(pin) != 6:
        return {'valid': False, 'error': 'Enter a valid 6-digit Indian PIN code.'}

    url = f'https://api.postalpincode.in/pincode/{pin}'
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'JanathaSyrup/1.0'})
        with urllib.request.urlopen(req, timeout=4) as resp:
            data = json.loads(resp.read().decode('utf-8'))
    except (urllib.error.URLError, TimeoutError, ValueError):
        return {'valid': False, 'network_error': True, 'error': 'India Post service unreachable.'}

    if not data or data[0].get('Status') != 'Success' or not data[0].get('PostOffice'):
        return {'valid': False, 'error': f'PIN code {pin} not found in India Post database.'}

    offices = data[0]['PostOffice']
    primary = offices[0]
    deliverable = any(po.get('DeliveryStatus') == 'Delivery' for po in offices)
    return {
        'valid': True,
        'pincode': pin,
        'post_office': primary.get('Name', ''),
        'district': primary.get('District', ''),
        'state': primary.get('State', ''),
        'country': primary.get('Country', 'India'),
        'deliverable': deliverable,
        'offices': [
            {
                'name': po.get('Name', ''),
                'branch_type': po.get('BranchType', ''),
                'delivery_status': po.get('DeliveryStatus', ''),
                'district': po.get('District', ''),
                'state': po.get('State', ''),
            }
            for po in offices[:10]
        ],
    }


def calculate_packing_breakdown(quantity, site_settings=None):
    """
    Calculate optimal minimum-cost packing using active PackingPackage tiers.
    Falls back to SiteSettings free-cans/batch calculation if no PackingPackage tiers exist.
    Returns (Decimal cost, list_of_package_descriptions).
    """
    qty = max(1, int(quantity or 1))
    packages = list(PackingPackage.objects.filter(is_active=True).order_by('bottles_per_package', 'package_cost'))
    if packages:
        max_cap = max(p.bottles_per_package for p in packages)
        limit = qty + max_cap
        INF = Decimal('9999999')
        dp = [INF] * (limit + 1)
        choice = [None] * (limit + 1)
        dp[0] = Decimal('0.00')
        for cap in range(1, limit + 1):
            for pkg in packages:
                prev = max(0, cap - pkg.bottles_per_package)
                cand = dp[prev] + pkg.package_cost
                if cand < dp[cap]:
                    dp[cap] = cand
                    choice[cap] = (prev, pkg)

        best_cap = min(range(qty, limit + 1), key=lambda c: dp[c])
        counts = {}
        cur = best_cap
        while cur > 0 and choice[cur]:
            prev, pkg = choice[cur]
            counts[pkg.name] = counts.get(pkg.name, 0) + 1
            cur = prev
        summary = [f'{cnt}x {name}' for name, cnt in counts.items()]
        return dp[best_cap], summary

    if site_settings is None:
        site_settings = SiteSettings.get_solo()
    if qty <= site_settings.packing_free_cans:
        return Decimal('0.00'), ['Free packing']
    extra = qty - site_settings.packing_free_cans
    batch_size = max(1, site_settings.packing_batch_size)
    batches = math.ceil(extra / batch_size)
    return Decimal(batches) * site_settings.packing_cost_per_batch, [f'{batches}x Standard Batch']


def calculate_packing_cost(quantity, site_settings=None):
    """Return only the calculated packing cost Decimal."""
    cost, _ = calculate_packing_breakdown(quantity, site_settings)
    return cost


def is_local_state(state_name, site_settings=None):
    if not state_name:
        return False
    if site_settings is None:
        site_settings = SiteSettings.get_solo()
    local_list = [s.strip().lower() for s in (site_settings.shipping_local_states or '').split(',') if s.strip()]
    return state_name.strip().lower() in local_list


def calculate_shipping_and_packing(pincode, quantity=1, state_hint=''):
    """
    Determine delivery availability, area/district/state, packing cost, and shipping cost.
    Checks explicit PincodeRule overrides first, then falls back to India Post + SiteSettings rules.
    """
    pin = str(pincode or '').strip()
    site_settings = SiteSettings.get_solo()
    calc_packing, packing_summary = calculate_packing_breakdown(quantity, site_settings)

    db_pin = IndiaPostPincode.objects.filter(pincode=pin).first() if pin else None

    if db_pin:
        area = f'{db_pin.office_name}, {db_pin.district}' if db_pin.office_name else db_pin.district
        if not db_pin.is_available:
            return {
                'available': False,
                'pincode': pin,
                'area_name': area,
                'district': db_pin.district,
                'state': db_pin.state,
                'packing_cost': float(calc_packing),
                'packing_summary': packing_summary,
                'shipping_cost': float(db_pin.shipping_cost),
                'estimated_days': db_pin.estimated_days,
                'source': 'india_post_db',
                'message': f'Sorry, delivery is currently disabled for {area}, {db_pin.state} ({pin}).',
            }
        return {
            'available': True,
            'pincode': pin,
            'area_name': area,
            'district': db_pin.district,
            'state': db_pin.state,
            'packing_cost': float(calc_packing),
            'packing_summary': packing_summary,
            'shipping_cost': float(db_pin.shipping_cost),
            'estimated_days': db_pin.estimated_days,
            'source': 'india_post_db',
            'message': f'Verified ({db_pin.district}, {db_pin.state}) • {db_pin.estimated_days} — Packing: ₹{calc_packing} | Shipping: ₹{db_pin.shipping_cost}',
        }

    postal = lookup_indian_pincode(pin) if (pin.isdigit() and len(pin) == 6) else {'valid': False}
    district = postal.get('district', '') if postal.get('valid') else ''
    state = (postal.get('state', '') if postal.get('valid') else '') or state_hint
    post_office = postal.get('post_office', '') if postal.get('valid') else ''

    # Not in custom PincodeRule table -> use India Post + SiteSettings automatic rates
    if pin.isdigit() and len(pin) == 6:
        if postal.get('valid'):
            local = is_local_state(state, site_settings)
            shipping = site_settings.shipping_local_rate if local else site_settings.shipping_other_rate
            est_days = '2-3 business days' if local else '4-7 business days'
            area = f'{post_office}, {district}' if post_office and district else (district or post_office or pin)
            return {
                'available': True,
                'pincode': pin,
                'area_name': area,
                'district': district,
                'state': state,
                'is_local': local,
                'packing_cost': float(calc_packing),
                'shipping_cost': float(shipping),
                'estimated_days': est_days,
                'source': 'india_post',
                'offices': postal.get('offices', []),
                'message': f'India Post Verified: {area}, {state} ({est_days}) — Packing: ₹{calc_packing} | Shipping: ₹{shipping}',
            }
        elif not postal.get('network_error'):
            return {
                'available': False,
                'pincode': pin,
                'message': postal.get('error', f'PIN code {pin} not found in India Post database.'),
            }

    # Fallback if India Post API is temporarily unreachable or state_hint is provided
    local = is_local_state(state, site_settings)
    shipping = site_settings.shipping_local_rate if local else site_settings.shipping_other_rate
    est_days = '2-3 business days' if local else '4-7 business days'
    return {
        'available': True,
        'pincode': pin,
        'area_name': state or pin,
        'district': district,
        'state': state,
        'is_local': local,
        'packing_cost': float(calc_packing),
        'shipping_cost': float(shipping),
        'estimated_days': est_days,
        'source': 'fallback',
        'message': f'Standard delivery to {pin} ({est_days}) — Packing: ₹{calc_packing} | Shipping: ₹{shipping}',
    }
