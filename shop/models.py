from django.db import models
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify


class Category(models.Model):
    """Product categories like Nannari, Rose, Fruit syrups etc."""
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='categories/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at', 'id']
        verbose_name_plural = 'Categories'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('shop') + f'?category={self.slug}'


class Product(models.Model):
    """Individual syrup products."""
    SIZE_CHOICES = [
        ('200ml', '200 ml'),
        ('500ml', '500 ml'),
        ('700ml', '700 ml'),
        ('750ml', '750 ml'),
        ('1L', '1 Litre'),
    ]

    name = models.CharField(max_length=300)
    slug = models.SlugField(max_length=300, unique=True)
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='products')
    description = models.TextField()
    ingredients = models.TextField(blank=True, default='')
    price = models.DecimalField(max_digits=10, decimal_places=2, help_text='Price in INR')
    discount_price = models.DecimalField(max_digits=10, decimal_places=2, blank=True, null=True, help_text='Discounted price in INR')
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text='Cost price in INR')
    tax_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0, help_text='Tax / GST %')
    packing_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text='Packing cost in INR')
    shipping_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0, help_text='Shipping cost in INR')
    image = models.ImageField(upload_to='products/')
    secondary_image = models.ImageField(upload_to='products/', blank=True, null=True, help_text='Secondary image displayed on hover')
    size = models.CharField(max_length=10, choices=SIZE_CHOICES, default='700ml')
    in_stock = models.BooleanField(default=True)
    featured = models.BooleanField(default=False, help_text='Show on homepage')
    available_pincodes = models.TextField(blank=True, default='', help_text='Comma-separated deliverable 6-digit PIN codes (blank = Nationwide)')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} ({self.get_size_display()})'

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse('product_detail', kwargs={'slug': self.slug})

    @property
    def effective_price(self):
        """Return discount price if available, else regular price."""
        return self.discount_price if self.discount_price else self.price

    @property
    def discount_percentage(self):
        """Calculate discount percentage."""
        if self.discount_price and self.price > 0:
            return int(((self.price - self.discount_price) / self.price) * 100)
        return 0

    @property
    def average_rating(self):
        """Calculate average rating from reviews."""
        reviews = self.reviews.all()
        if reviews.exists():
            return round(sum(r.rating for r in reviews) / reviews.count(), 1)
        return 0

    @property
    def image_url(self):
        """Return a reliable image URL mapped to static assets on serverless environments."""
        from django.conf import settings
        mapping = {
            'ice': 'icecream-syrup.png',
            'grape': 'grape-crush.png',
            'pineapple': 'pineapple-crush.png',
            'orange': 'orange-crush.png',
            'mango': 'mango-crush.png',
            'rose': 'rose-syrup.png',
            'sarasaparilla': 'sarasaparilla-syrup.png',
            'nannari': 'nannari-syrup.png',
        }
        slug_lower = (self.slug or '').lower()
        name_lower = (self.name or '').lower()
        for key, filename in mapping.items():
            if key in slug_lower or key in name_lower:
                return f"{settings.STATIC_URL}images/products/{filename}"
        if self.image:
            return self.image.url
        return f"{settings.STATIC_URL}images/logo.png"

    @property
    def secondary_image_url(self):
        """Return a reliable secondary image URL."""
        from django.conf import settings
        mapping = {
            'ice': 'icecream-syrup.png',
            'grape': 'grape-crush.png',
            'pineapple': 'pineapple-crush.png',
            'orange': 'orange-crush.png',
            'mango': 'mango-crush.png',
            'rose': 'rose-secondary.png',
            'sarasaparilla': 'sarasaparilla-secondary.png',
            'nannari': 'nannari-secondary.png',
        }
        slug_lower = (self.slug or '').lower()
        name_lower = (self.name or '').lower()
        for key, filename in mapping.items():
            if key in slug_lower or key in name_lower:
                return f"{settings.STATIC_URL}images/products/{filename}"
        if self.secondary_image:
            return self.secondary_image.url
        return None

    @property
    def review_count(self):
        return self.reviews.count()

    @property
    def total_cost(self):
        return (self.cost_price or 0) + (self.packing_cost or 0) + (self.shipping_cost or 0)

    @property
    def base_price(self):
        """Return base price excluding inclusive tax."""
        if not self.tax_percent:
            return self.effective_price
        from decimal import Decimal
        divisor = Decimal('1') + (self.tax_percent / Decimal('100'))
        return round(self.effective_price / divisor, 2)

    @property
    def tax_amount(self):
        """Return tax amount included in effective_price (inclusive of tax)."""
        if not self.tax_percent:
            return 0
        return round(self.effective_price - self.base_price, 2)

    @property
    def profit_per_unit(self):
        return self.effective_price - self.total_cost

    @property
    def pincode_list(self):
        return [p.strip() for p in (self.available_pincodes or '').split(',') if p.strip()]

    def is_deliverable_to(self, pincode):
        pins = self.pincode_list
        return str(pincode or '').strip() in pins



class Review(models.Model):
    """Customer product reviews."""
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='reviews')
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    rating = models.IntegerField(choices=[(i, str(i)) for i in range(1, 6)])
    comment = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        unique_together = ('product', 'user')

    def __str__(self):
        return f'{self.user.username} - {self.product.name} ({self.rating}★)'


class Order(models.Model):
    """Customer orders."""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('confirmed', 'Confirmed'),
        ('processing', 'Processing'),
        ('shipped', 'Shipped'),
        ('delivered', 'Delivered'),
        ('cancelled', 'Cancelled'),
    ]

    PAYMENT_CHOICES = [
        ('upi', 'UPI Payment'),
        ('cod', 'Cash on Delivery'),
        ('card', 'Credit/Debit Card'),
        ('netbanking', 'Net Banking'),
    ]

    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='orders')
    order_number = models.CharField(max_length=20, unique=True, editable=False)
    full_name = models.CharField(max_length=200)
    email = models.EmailField()
    phone = models.CharField(max_length=15)
    address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    pincode = models.CharField(max_length=10)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_CHOICES, default='upi')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Order #{self.order_number} — {self.full_name}'

    def save(self, *args, **kwargs):
        if not self.order_number:
            import random
            import string
            self.order_number = 'JS' + ''.join(random.choices(string.digits, k=8))
        super().save(*args, **kwargs)


class OrderItem(models.Model):
    """Individual items within an order."""
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True)
    product_name = models.CharField(max_length=300)
    quantity = models.PositiveIntegerField(default=1)
    price = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f'{self.product_name} x {self.quantity}'

    @property
    def subtotal(self):
        if self.price is None:
            return 0
        return self.price * self.quantity


class ContactMessage(models.Model):
    """Contact form submissions."""
    name = models.CharField(max_length=200)
    email = models.EmailField()
    phone = models.CharField(max_length=15, blank=True)
    subject = models.CharField(max_length=300)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.name} — {self.subject}'


class NewsletterSubscriber(models.Model):
    """Newsletter email subscribers."""
    email = models.EmailField(unique=True)
    subscribed_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.email


class DeliveryOrder(Order):
    """Proxy model for delivery staff — provides a restricted admin view."""
    class Meta:
        proxy = True
        verbose_name = 'Delivery Order'
        verbose_name_plural = 'Delivery Orders'


class Offer(models.Model):
    """Promotional offers: First order, coupon codes, combos, seasonal."""
    OFFER_TYPE_CHOICES = [
        ('first_order', 'First Order Offer'),
        ('coupon', 'Coupon Code Offer'),
        ('combo', 'Combo Offer'),
        ('seasonal', 'Seasonal Offer'),
    ]
    DISCOUNT_TYPE_CHOICES = [
        ('percent', 'Percentage (%)'),
        ('flat', 'Flat Amount (Rs.)'),
    ]

    title = models.CharField(max_length=200)
    offer_type = models.CharField(max_length=20, choices=OFFER_TYPE_CHOICES, default='coupon')
    code = models.CharField(max_length=50, blank=True, help_text='Coupon code if applicable')
    discount_type = models.CharField(max_length=10, choices=DISCOUNT_TYPE_CHOICES, default='percent')
    discount_value = models.DecimalField(max_digits=10, decimal_places=2, default=10)
    min_order_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    usage_count = models.PositiveIntegerField(default=0)
    valid_from = models.DateField(null=True, blank=True)
    valid_until = models.DateField(null=True, blank=True)
    applicable_categories = models.ManyToManyField(Category, blank=True, related_name='offers')
    applicable_products = models.ManyToManyField(Product, blank=True, related_name='offers')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.title} ({self.get_offer_type_display()})'


class SiteSettings(models.Model):
    """Editable storefront details: About Us, Contact info, and YouTube player."""
    about_title = models.CharField(max_length=250, default='The Visionary Behind Janatha')
    about_subtitle = models.CharField(max_length=250, default='About Dr. P.V. Varadarajan')
    about_content = models.TextField(
        default=(
            'In 1960, Dr. P.V. Varadarajan researched on Siddha Medicines and succeeded in earning his R.I.M.P Doctorate '
            'from the Tamil Nadu Government. In 1961, he founded Janatha along with his two brothers, P.V. Muthusamy '
            'and R.V. Ramachandran, growing into one of the largest suppliers of Nannari Syrup and authentic fruit crushes.'
        )
    )
    contact_address = models.TextField(
        default='Janatha Syrup Manufacturing Co.\nIndustrial Area, Tamil Nadu, India'
    )
    contact_phone = models.CharField(max_length=50, default='+91 9566611866')
    contact_email = models.CharField(max_length=200, default='info@janatasyrup.com')
    contact_hours = models.CharField(max_length=200, default='Mon - Sat: 9:00 AM - 6:00 PM | Sunday: Closed')
    youtube_video_url = models.URLField(blank=True, default='', help_text='YouTube video URL for homepage player')
    youtube_video_title = models.CharField(max_length=200, blank=True, default='Discover Janatha Syrup')
    common_tax_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0, help_text='Common inclusive GST/Tax % for all products')
    shipping_local_states = models.CharField(
        max_length=500,
        default='Tamil Nadu, Kerala, Puducherry',
        help_text='Comma-separated states for local shipping rate'
    )
    shipping_local_rate = models.DecimalField(max_digits=10, decimal_places=2, default=40)
    shipping_other_rate = models.DecimalField(max_digits=10, decimal_places=2, default=80)
    packing_free_cans = models.PositiveIntegerField(default=2)
    packing_batch_size = models.PositiveIntegerField(default=4)
    packing_cost_per_batch = models.DecimalField(max_digits=10, decimal_places=2, default=20)
    announcement_text = models.TextField(default='Free shipping on orders above ₹500', help_text='Enter one announcement per line')
    announcement_active = models.BooleanField(default=True)
    announcement_bg_color = models.CharField(max_length=20, default='#D41920')
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def announcement_lines(self):
        lines = [line.strip() for line in (self.announcement_text or '').splitlines() if line.strip()]
        return lines or ['Free shipping on orders above ₹500']

    class Meta:
        verbose_name = 'Site Settings'
        verbose_name_plural = 'Site Settings'

    def __str__(self):
        return 'Storefront Site Settings'

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def youtube_video_id(self):
        url = (self.youtube_video_url or '').strip()
        if not url:
            return ''
        import re
        match = re.search(r'(?:v=|youtu\.be/|embed/|shorts/)([A-Za-z0-9_-]{11})', url)
        return match.group(1) if match else ''

    @property
    def youtube_embed_url(self):
        vid = self.youtube_video_id
        return f'https://www.youtube.com/embed/{vid}' if vid else ''


class VisitorLog(models.Model):
    """Tracks daily unique website visitors (1 entry per IP address per day)."""
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    visit_date = models.DateField(default=timezone.localdate, db_index=True)
    view_count = models.PositiveIntegerField(default=1)
    path = models.CharField(max_length=500)
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)
    device = models.CharField(max_length=120, blank=True, default='')
    user_agent = models.CharField(max_length=300, blank=True)
    referrer = models.CharField(max_length=500, blank=True)
    visited_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-visit_date', '-visited_at']
        unique_together = ('visit_date', 'ip_address')

    def __str__(self):
        return f'{self.visit_date} | {self.ip_address or "unknown"} ({self.view_count} views)'


class HeroBanner(models.Model):
    """Homepage scrolling carousel banners with separate PC and Mobile images."""
    title = models.CharField(max_length=200, blank=True, default='Promotional Banner')
    pc_image = models.ImageField(upload_to='banners/', blank=True, null=True)
    mobile_image = models.ImageField(upload_to='banners/', blank=True, null=True)
    static_pc_path = models.CharField(max_length=300, blank=True, default='')
    static_mobile_path = models.CharField(max_length=300, blank=True, default='')
    link_url = models.CharField(max_length=300, blank=True, default='/shop/')
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['display_order', 'id']

    def __str__(self):
        return self.title or f'Banner #{self.id}'

    @property
    def pc_image_url(self):
        from django.conf import settings
        if self.pc_image:
            return self.pc_image.url
        if self.static_pc_path:
            return f'{settings.STATIC_URL}{self.static_pc_path}'
        if self.mobile_image:
            return self.mobile_image.url
        return ''

    @property
    def mobile_image_url(self):
        from django.conf import settings
        if self.mobile_image:
            return self.mobile_image.url
        if self.static_mobile_path:
            return f'{settings.STATIC_URL}{self.static_mobile_path}'
        return self.pc_image_url


class PackingPackage(models.Model):
    """Configurable packing tiers by bottles per package and package cost."""
    name = models.CharField(max_length=150)
    bottles_per_package = models.PositiveIntegerField(default=1)
    package_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['bottles_per_package', 'package_cost']

    def __str__(self):
        return f'{self.name} ({self.bottles_per_package} bottles - Rs.{self.package_cost})'


class IndiaPostPincode(models.Model):
    """India Post Pincode Directory (data.gov.in, GODL-India) with delivery & shipping rules."""
    pincode = models.CharField(max_length=10, db_index=True)
    office_name = models.CharField(max_length=200, blank=True)
    district = models.CharField(max_length=120, db_index=True)
    state = models.CharField(max_length=120, db_index=True)
    delivery_status = models.CharField(max_length=50, default='Delivery')
    is_available = models.BooleanField(default=True, db_index=True)
    shipping_cost = models.DecimalField(max_digits=10, decimal_places=2, default=49)
    estimated_days = models.CharField(max_length=50, default='2-4 business days')

    class Meta:
        ordering = ['state', 'district', 'pincode']
        indexes = [
            models.Index(fields=['state', 'district']),
            models.Index(fields=['pincode', 'is_available']),
        ]

    def __str__(self):
        return f'{self.pincode} - {self.office_name} ({self.district}, {self.state})'


class CustomerProfile(models.Model):
    """Customer profile auto-created from checkout or registration, with OTP verification."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='customer_profile')
    phone = models.CharField(max_length=15, blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100, blank=True)
    pincode = models.CharField(max_length=10, blank=True)
    otp_code = models.CharField(max_length=6, blank=True)
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f'{self.user.username} ({self.phone or self.user.email})'


class CustomerAddress(models.Model):
    """Saved delivery addresses for a customer (up to 3 per user)."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='addresses')
    label = models.CharField(max_length=50, default='Home')
    full_name = models.CharField(max_length=200)
    phone = models.CharField(max_length=15)
    address = models.TextField()
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    pincode = models.CharField(max_length=10)
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-is_default', '-created_at']

    def __str__(self):
        return f'{self.label} — {self.city} ({self.pincode})'


class Recipe(models.Model):
    """Blog-style recipes featuring Janatha Syrup products."""
    title = models.CharField(max_length=250)
    slug = models.SlugField(max_length=280, unique=True)
    image = models.ImageField(upload_to='recipes/', blank=True, null=True)
    description = models.TextField()
    products_used = models.ManyToManyField(Product, blank=True, related_name='recipes')
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.title)[:240] or 'recipe'
            slug = base
            idx = 1
            while Recipe.objects.filter(slug=slug).exclude(pk=self.pk).exists():
                slug = f'{base}-{idx}'
                idx += 1
            self.slug = slug
        super().save(*args, **kwargs)

