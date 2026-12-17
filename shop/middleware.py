import socket
from django.utils import timezone
from .models import VisitorLog


def _get_local_wifi_ip():
    """Return the machine's active LAN/Wi-Fi IPv4 address when accessed via localhost."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.settimeout(0.2)
        s.connect(('10.255.255.255', 1))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith('127.'):
            return ip
    except Exception:
        pass
    try:
        hostname_ip = socket.gethostbyname(socket.gethostname())
        if hostname_ip and not hostname_ip.startswith('127.'):
            return hostname_ip
    except Exception:
        pass
    return '127.0.0.1'


def _get_client_ip(request):
    for header in ('HTTP_CF_CONNECTING_IP', 'HTTP_X_FORWARDED_FOR', 'HTTP_X_REAL_IP'):
        val = request.META.get(header)
        if val:
            ip = val.split(',')[0].strip()
            if ip:
                return _get_local_wifi_ip() if ip in ('127.0.0.1', '::1') else ip
    ip = request.META.get('REMOTE_ADDR', '127.0.0.1')
    return _get_local_wifi_ip() if ip in ('127.0.0.1', '::1') else ip


def _parse_device(ua):
    ua_l = (ua or '').lower()
    if 'iphone' in ua_l:
        os_name = 'iPhone'
    elif 'ipad' in ua_l:
        os_name = 'iPad'
    elif 'android' in ua_l:
        os_name = 'Android'
    elif 'windows' in ua_l:
        os_name = 'Windows'
    elif 'mac os' in ua_l or 'macintosh' in ua_l:
        os_name = 'macOS'
    elif 'linux' in ua_l:
        os_name = 'Linux'
    else:
        os_name = 'Other OS'

    if 'edg/' in ua_l:
        browser = 'Edge'
    elif 'chrome/' in ua_l and 'edg/' not in ua_l:
        browser = 'Chrome'
    elif 'firefox/' in ua_l:
        browser = 'Firefox'
    elif 'safari/' in ua_l and 'chrome/' not in ua_l:
        browser = 'Safari'
    else:
        browser = 'Browser'
    return f'{os_name} • {browser}'


class VisitorTrackingMiddleware:
    """Logs 1 daily entry per Wi-Fi/client IP address, updating view_count & last page."""

    EXCLUDED_PREFIXES = (
        '/admin/', '/django-admin/', '/static/', '/media/',
        '/favicon.ico', '/check-pincode/', '/wishlist/toggle/',
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        if request.method == 'GET' and not any(request.path.startswith(p) for p in self.EXCLUDED_PREFIXES):
            try:
                ip = _get_client_ip(request)
                today = timezone.localdate()
                ua = request.META.get('HTTP_USER_AGENT', '')[:300]
                device = _parse_device(ua)
                ref = request.META.get('HTTP_REFERER', '')[:500]
                auth_user = request.user if request.user.is_authenticated else None

                obj, created = VisitorLog.objects.get_or_create(
                    visit_date=today,
                    ip_address=ip,
                    defaults={
                        'path': request.path[:500],
                        'user': auth_user,
                        'device': device,
                        'user_agent': ua,
                        'referrer': ref,
                        'view_count': 1,
                    },
                )
                if not created:
                    obj.view_count += 1
                    obj.path = request.path[:500]
                    obj.device = device
                    if auth_user:
                        obj.user = auth_user
                    obj.save(update_fields=['view_count', 'path', 'device', 'user', 'visited_at'])
            except Exception:
                pass

        return response
