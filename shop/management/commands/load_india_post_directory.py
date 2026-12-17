import csv
from decimal import Decimal
from django.core.management.base import BaseCommand
from shop.models import IndiaPostPincode, PackingPackage, SiteSettings


STARTER_PINCODES = [
    # Tamil Nadu (Local)
    ('600001', 'Chennai G.P.O.', 'Chennai', 'Tamil Nadu', 'Delivery', True, Decimal('40'), '1-2 business days'),
    ('600020', 'Adyar S.O', 'Chennai', 'Tamil Nadu', 'Delivery', True, Decimal('40'), '1-2 business days'),
    ('600040', 'Anna Nagar S.O', 'Chennai', 'Tamil Nadu', 'Delivery', True, Decimal('40'), '1-2 business days'),
    ('641001', 'Coimbatore H.O', 'Coimbatore', 'Tamil Nadu', 'Delivery', True, Decimal('40'), '2-3 business days'),
    ('625001', 'Madurai H.O', 'Madurai', 'Tamil Nadu', 'Delivery', True, Decimal('40'), '2-3 business days'),
    ('620001', 'Tiruchirappalli H.O', 'Tiruchirappalli', 'Tamil Nadu', 'Delivery', True, Decimal('40'), '2-3 business days'),
    ('636001', 'Salem H.O', 'Salem', 'Tamil Nadu', 'Delivery', True, Decimal('40'), '2-3 business days'),
    ('627001', 'Tirunelveli H.O', 'Tirunelveli', 'Tamil Nadu', 'Delivery', True, Decimal('40'), '2-3 business days'),
    ('613001', 'Thanjavur H.O', 'Thanjavur', 'Tamil Nadu', 'Delivery', True, Decimal('40'), '2-3 business days'),
    ('632001', 'Vellore H.O', 'Vellore', 'Tamil Nadu', 'Delivery', True, Decimal('40'), '2-3 business days'),
    ('638001', 'Erode H.O', 'Erode', 'Tamil Nadu', 'Delivery', True, Decimal('40'), '2-3 business days'),
    ('624001', 'Dindigul H.O', 'Dindigul', 'Tamil Nadu', 'Delivery', True, Decimal('40'), '2-3 business days'),
    # Puducherry & Kerala (Local)
    ('605001', 'Pondicherry H.O', 'Puducherry', 'Puducherry', 'Delivery', True, Decimal('40'), '2-3 business days'),
    ('682001', 'Ernakulam H.O', 'Ernakulam', 'Kerala', 'Delivery', True, Decimal('45'), '2-4 business days'),
    ('695001', 'Thiruvananthapuram G.P.O.', 'Thiruvananthapuram', 'Kerala', 'Delivery', True, Decimal('45'), '2-4 business days'),
    ('673001', 'Kozhikode H.O', 'Kozhikode', 'Kerala', 'Delivery', True, Decimal('45'), '2-4 business days'),
    # Karnataka, AP, Telangana
    ('560001', 'Bengaluru G.P.O.', 'Bengaluru Urban', 'Karnataka', 'Delivery', True, Decimal('60'), '3-5 business days'),
    ('570001', 'Mysuru H.O', 'Mysuru', 'Karnataka', 'Delivery', True, Decimal('60'), '3-5 business days'),
    ('500001', 'Hyderabad G.P.O.', 'Hyderabad', 'Telangana', 'Delivery', True, Decimal('70'), '3-5 business days'),
    ('520001', 'Vijayawada H.O', 'Krishna', 'Andhra Pradesh', 'Delivery', True, Decimal('70'), '3-5 business days'),
    ('530001', 'Visakhapatnam H.O', 'Visakhapatnam', 'Andhra Pradesh', 'Delivery', True, Decimal('70'), '4-6 business days'),
    # Rest of India
    ('400001', 'Mumbai G.P.O.', 'Mumbai', 'Maharashtra', 'Delivery', True, Decimal('80'), '4-6 business days'),
    ('411001', 'Pune H.O', 'Pune', 'Maharashtra', 'Delivery', True, Decimal('80'), '4-6 business days'),
    ('110001', 'New Delhi G.P.O.', 'New Delhi', 'Delhi', 'Delivery', True, Decimal('85'), '5-7 business days'),
    ('380001', 'Ahmedabad G.P.O.', 'Ahmedabad', 'Gujarat', 'Delivery', True, Decimal('85'), '5-7 business days'),
    ('700001', 'Kolkata G.P.O.', 'Kolkata', 'West Bengal', 'Delivery', True, Decimal('85'), '5-7 business days'),
]


def import_india_post_csv(file_obj, default_local_rate=Decimal('40'), default_other_rate=Decimal('80'), local_states=None):
    """Parse an India Post data.gov.in CSV stream and bulk-load into IndiaPostPincode."""
    if local_states is None:
        local_states = {'tamil nadu', 'kerala', 'puducherry'}
    reader = csv.DictReader(file_obj)
    # Normalize header keys
    batch = []
    count = 0
    for row in reader:
        norm = {k.strip().lower(): (v or '').strip() for k, v in row.items() if k}
        pin = norm.get('pincode') or norm.get('pin') or norm.get('pin code') or ''
        if not pin:
            continue
        office = (norm.get('officename') or norm.get('office_name') or norm.get('office name') or '').strip()
        district = (norm.get('district') or norm.get('districtname') or '').strip().title()
        state = (norm.get('statename') or norm.get('state') or '').strip().title()
        delivery = norm.get('delivery') or norm.get('deliverystatus') or 'Delivery'
        is_local = state.lower() in local_states
        batch.append(IndiaPostPincode(
            pincode=pin[:10],
            office_name=office[:200],
            district=district[:120],
            state=state[:120],
            delivery_status=delivery[:50],
            is_available=(delivery.lower() != 'non-delivery'),
            shipping_cost=default_local_rate if is_local else default_other_rate,
            estimated_days='2-3 business days' if is_local else '4-7 business days',
        ))
        if len(batch) >= 5000:
            IndiaPostPincode.objects.bulk_create(batch, ignore_conflicts=True)
            count += len(batch)
            batch = []
    if batch:
        IndiaPostPincode.objects.bulk_create(batch, ignore_conflicts=True)
        count += len(batch)
    return count


class Command(BaseCommand):
    help = 'Load India Post Pincode Directory (data.gov.in, GODL-India) and default Packing Packages'

    def add_arguments(self, parser):
        parser.add_argument('--csv', type=str, help='Path to downloaded data.gov.in India Post CSV file')

    def handle(self, *args, **options):
        if not PackingPackage.objects.exists():
            PackingPackage.objects.bulk_create([
                PackingPackage(name='1-Bottle Safe Box', bottles_per_package=1, package_cost=Decimal('15.00')),
                PackingPackage(name='2-Bottle Box', bottles_per_package=2, package_cost=Decimal('25.00')),
                PackingPackage(name='4-Bottle Carton', bottles_per_package=4, package_cost=Decimal('40.00')),
                PackingPackage(name='6-Bottle Master Carton', bottles_per_package=6, package_cost=Decimal('55.00')),
            ])
            self.stdout.write(self.style.SUCCESS('Created default PackingPackage tiers.'))

        csv_path = options.get('csv')
        if csv_path:
            site = SiteSettings.get_solo()
            local_states = {s.strip().lower() for s in site.shipping_local_states.split(',') if s.strip()}
            IndiaPostPincode.objects.all().delete()
            with open(csv_path, 'r', encoding='utf-8-sig', errors='replace') as f:
                loaded = import_india_post_csv(f, site.shipping_local_rate, site.shipping_other_rate, local_states)
            self.stdout.write(self.style.SUCCESS(f'Loaded {loaded} India Post pincodes from CSV.'))
        elif not IndiaPostPincode.objects.exists():
            objs = [
                IndiaPostPincode(
                    pincode=p, office_name=o, district=d, state=s,
                    delivery_status=ds, is_available=avail,
                    shipping_cost=cost, estimated_days=days,
                )
                for p, o, d, s, ds, avail, cost, days in STARTER_PINCODES
            ]
            IndiaPostPincode.objects.bulk_create(objs)
            self.stdout.write(self.style.SUCCESS(f'Loaded {len(objs)} starter India Post pincodes.'))
        else:
            self.stdout.write('India Post directory already populated.')
