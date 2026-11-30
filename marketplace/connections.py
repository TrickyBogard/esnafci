"""Modular four-method marketplace connection registry and security boundaries.

Supported connection methods:
- api_credentials: explicit env-configured read-only API credentials
- official_oauth: official OAuth 2.0 authorization flow (e.g. Amazon LWA)
- browser_assistant: user-controlled browser assistant (synthetic-verified only)
- file_transfer: vendor-neutral local file import (JSON/CSV/XLSX)

No account passwords, session cookies, or MFA codes are ever collected or stored.
Unverified connections never claim live readiness, and real marketplace automation
remains disabled until both platform permissions and real test access are verified.
"""
from dataclasses import dataclass
import re
from urllib.parse import urlsplit

from .base import ConfigurationError

CONNECTION_METHODS = (
    "api_credentials",
    "official_oauth",
    "browser_assistant",
    "file_transfer",
)

METHOD_LABELS = {
    "api_credentials": "API kimlik bilgileri",
    "official_oauth": "Resmî OAuth yetkilendirmesi",
    "browser_assistant": "Kullanıcı kontrollü tarayıcı asistanı",
    "file_transfer": "Dosya aktarımı",
}

LEGACY_METHOD_ALIAS = {
    "manual": "file_transfer",
}

SENSITIVE_FIELD_NAMES = frozenset({
    "password", "passwd", "pass", "pwd", "sifre", "şifre", "parola",
    "cookie", "cookies", "set-cookie", "set_cookie", "session_cookie",
    "session", "session_id", "sessionid", "sid", "jsessionid", "phpsessid",
    "mfa", "mfa_code", "2fa", "2fa_code", "totp", "otp", "otp_code",
    "sms_code", "verification_code", "auth_code", "pin", "pin_code",
})

OFFICIAL_PANEL_HOSTS = frozenset({
    "partner.trendyol.com",
    "merchant.hepsiburada.com",
    "sellercentral.amazon.com.tr",
    "partner.ciceksepeti.com",
    "isortagim.pazarama.com",
    "panel.getir.com",
})


class SecurityBoundaryError(ConfigurationError):
    """Raised when forbidden credentials, cookies, MFA codes, or unsafe URLs appear."""


def validate_method(method):
    """Validate and normalize a connection method identifier."""
    if not isinstance(method, str):
        raise ConfigurationError("Geçersiz bağlantı yöntemi.")
    normalized = LEGACY_METHOD_ALIAS.get(method.strip(), method.strip())
    if normalized not in CONNECTION_METHODS:
        raise ConfigurationError("Desteklenmeyen bağlantı yöntemi.")
    return normalized


def reject_sensitive_fields(mapping):
    """Fail closed if any mapping key resembles a password, session cookie, or MFA code."""
    if isinstance(mapping, dict):
        for key, value in mapping.items():
            norm = re.sub(r"[^a-z0-9_]+", "_", str(key).strip().lower()).strip("_")
            if norm in SENSITIVE_FIELD_NAMES or any(
                token in norm for token in ("password", "passwd", "parola", "sifre", "cookie", "mfa", "totp", "otp")
            ):
                raise SecurityBoundaryError(
                    "Hesap şifresi, oturum çerezi ve MFA kodu toplanamaz veya saklanamaz."
                )
            reject_sensitive_fields(value)
    elif isinstance(mapping, (list, tuple)):
        for item in mapping:
            reject_sensitive_fields(item)


def validate_official_panel_url(url, *, extra_allowed_hosts=()):
    """Verify an official seller panel URL is strict HTTPS on an allowlisted host."""
    if url is None:
        return None
    if not isinstance(url, str) or not url.strip() or len(url) > 512:
        raise SecurityBoundaryError("Geçersiz satıcı paneli adresi.")
    if any(ord(c) < 33 or ord(c) > 126 for c in url):
        raise SecurityBoundaryError("Satıcı paneli adresi geçersiz karakter içeriyor.")
    parsed = urlsplit(url)
    allowed_hosts = OFFICIAL_PANEL_HOSTS | frozenset(extra_allowed_hosts)
    if (
        parsed.scheme != "https"
        or parsed.username is not None
        or parsed.password is not None
        or not parsed.hostname
        or parsed.hostname.lower() not in allowed_hosts
        or parsed.port is not None
        or parsed.fragment
        or parsed.query
    ):
        raise SecurityBoundaryError("Yalnızca doğrulanan resmî HTTPS satıcı paneli adreslerine izin verilir.")
    return url


@dataclass(frozen=True)
class ChannelSpec:
    """Modular descriptor for a built-in or future sales channel."""
    slug: str
    name: str
    supported_methods: tuple[str, ...]
    default_method: str
    official_panel_url: str | None = None
    oauth_authorize_url: str | None = None
    api_implemented: bool = False
    platform_permission_verified: bool = False
    real_test_access_verified: bool = False
    live_verified: bool = False
    builtin: bool = True

    def __post_init__(self):
        if not isinstance(self.slug, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", self.slug):
            raise ConfigurationError("Geçersiz kanal kodu.")
        if not isinstance(self.name, str) or not self.name.strip() or len(self.name) > 80:
            raise ConfigurationError("Geçersiz kanal adı.")
        methods = tuple(validate_method(m) for m in self.supported_methods)
        if not methods or len(set(methods)) != len(methods):
            raise ConfigurationError("Kanal bağlantı yöntemleri geçersiz.")
        object.__setattr__(self, "supported_methods", methods)
        default = validate_method(self.default_method)
        if default not in methods:
            raise ConfigurationError("Varsayılan bağlantı yöntemi desteklenenler arasında olmalı.")
        object.__setattr__(self, "default_method", default)
        if self.official_panel_url is not None:
            host = urlsplit(self.official_panel_url).hostname
            extra = (host.lower(),) if not self.builtin and host else ()
            validate_official_panel_url(self.official_panel_url, extra_allowed_hosts=extra)
        if self.oauth_authorize_url is not None:
            parsed_oauth = urlsplit(self.oauth_authorize_url)
            if parsed_oauth.scheme != "https" or not parsed_oauth.hostname or parsed_oauth.username or parsed_oauth.password:
                raise SecurityBoundaryError("Geçersiz OAuth yetkilendirme adresi.")

    @property
    def automation_enabled(self):
        """Real marketplace automation requires both platform permissions and verified test access."""
        return bool(self.platform_permission_verified and self.real_test_access_verified)

    def supports(self, method):
        return validate_method(method) in self.supported_methods

    def connection_status(self, selected_method=None):
        """Return a truthful status description; unverified connections never report as working."""
        method = validate_method(selected_method or self.default_method)
        if not self.supports(method):
            return {
                "method": method,
                "method_label": METHOD_LABELS[method],
                "verified": False,
                "automation_enabled": False,
                "badge": "Desteklenmiyor",
                "detail": "Bu kanal seçilen bağlantı yöntemini desteklemiyor",
            }
        if method == "api_credentials":
            badge = "Doğrulama bekliyor" if self.api_implemented and not self.live_verified else ("Doğrulanmadı" if self.api_implemented else "API uygulanmadı")
            detail = (
                "Salt-okunur API adaptörü hazır · canlı doğrulanmadı"
                if self.api_implemented
                else "Resmî API sözleşmesi ve test erişimi bekleniyor"
            )
            return {
                "method": method,
                "method_label": METHOD_LABELS[method],
                "verified": self.live_verified,
                "automation_enabled": self.automation_enabled,
                "badge": badge,
                "detail": detail,
            }
        if method == "official_oauth":
            detail = (
                "Resmî OAuth yetkilendirmesi hazır · canlı test erişimi doğrulanmadı"
                if self.oauth_authorize_url
                else "Bu kanal için resmî OAuth uç noktası henüz doğrulanmadı"
            )
            return {
                "method": method,
                "method_label": METHOD_LABELS[method],
                "verified": self.live_verified,
                "automation_enabled": self.automation_enabled,
                "badge": "OAuth doğrulaması bekliyor",
                "detail": detail,
            }
        if method == "browser_assistant":
            return {
                "method": method,
                "method_label": METHOD_LABELS[method],
                "verified": False,
                "automation_enabled": self.automation_enabled,
                "badge": "Sentetik test / canlı otomasyon kapalı",
                "detail": "Yalnız kullanıcı kontrollü yönlendirme ve sentetik sayfa doğrulaması etkin; gerçek mağaza otomasyonu kapalı",
            }
        return {
            "method": "file_transfer",
            "method_label": METHOD_LABELS["file_transfer"],
            "verified": False,
            "automation_enabled": False,
            "badge": "Yerel dosya aktarımı",
            "detail": "Kullanıcı tarafından aktarılan JSON/CSV/XLSX dosyalarıyla yerel çalışma · canlı bağlantı yok",
        }


def _slugify(name):
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    cleaned = re.sub(r"[^a-z0-9]+", "-", name.translate(tr_map).lower()).strip("-")
    return cleaned or "custom-channel"


class ChannelRegistry:
    """Modular registry for built-in marketplaces and future channels."""

    def __init__(self, specs=()):
        self._by_name = {}
        self._by_slug = {}
        for spec in specs:
            self.register(spec)

    def register(self, spec):
        if not isinstance(spec, ChannelSpec):
            raise ConfigurationError("ChannelSpec bekleniyor.")
        key = spec.name.casefold()
        if key in self._by_name or spec.slug in self._by_slug:
            raise ConfigurationError("Bu kanal veya kısa ad zaten kayıtlı.")
        self._by_name[key] = spec
        self._by_slug[spec.slug] = spec
        return spec

    def get(self, name):
        if not isinstance(name, str) or not name.strip():
            return None
        return self._by_name.get(name.strip().casefold())

    def by_slug(self, slug):
        if not isinstance(slug, str):
            return None
        return self._by_slug.get(slug.strip().lower())

    def list_specs(self):
        return tuple(self._by_name.values())

    def resolve(self, name):
        """Return registered ChannelSpec, or a safe modular future-channel descriptor."""
        existing = self.get(name)
        if existing is not None:
            return existing
        clean_name = name.strip() if isinstance(name, str) and name.strip() else "Özel Kanal"
        return ChannelSpec(
            slug=_slugify(clean_name)[:64],
            name=clean_name[:80],
            supported_methods=("file_transfer", "browser_assistant", "api_credentials", "official_oauth"),
            default_method="file_transfer",
            official_panel_url=None,
            oauth_authorize_url=None,
            api_implemented=False,
            platform_permission_verified=False,
            real_test_access_verified=False,
            live_verified=False,
            builtin=False,
        )

    def safe_panel_url(self, channel_name):
        spec = self.resolve(channel_name)
        if spec.official_panel_url is None:
            raise ConfigurationError("Bu kanal için doğrulanmış resmî satıcı paneli adresi kayıtlı değil.")
        allowed = (urlsplit(spec.official_panel_url).hostname.lower(),) if not spec.builtin else ()
        return validate_official_panel_url(spec.official_panel_url, extra_allowed_hosts=allowed)


BUILTIN_CHANNELS = (
    ChannelSpec(
        slug="trendyol",
        name="Trendyol",
        supported_methods=("api_credentials", "browser_assistant", "file_transfer"),
        default_method="api_credentials",
        official_panel_url="https://partner.trendyol.com/",
        api_implemented=True,
    ),
    ChannelSpec(
        slug="hepsiburada",
        name="Hepsiburada",
        supported_methods=("api_credentials", "browser_assistant", "file_transfer"),
        default_method="api_credentials",
        official_panel_url="https://merchant.hepsiburada.com/",
        api_implemented=True,
    ),
    ChannelSpec(
        slug="amazon",
        name="Amazon",
        supported_methods=("official_oauth", "api_credentials", "browser_assistant", "file_transfer"),
        default_method="official_oauth",
        official_panel_url="https://sellercentral.amazon.com.tr/",
        oauth_authorize_url="https://sellercentral.amazon.com.tr/apps/authorize/consent",
        api_implemented=True,
    ),
    ChannelSpec(
        slug="ciceksepeti",
        name="Çiçeksepeti",
        supported_methods=("api_credentials", "browser_assistant", "file_transfer"),
        default_method="api_credentials",
        official_panel_url="https://partner.ciceksepeti.com/",
        api_implemented=True,
    ),
    ChannelSpec(
        slug="pazarama",
        name="Pazarama",
        supported_methods=("file_transfer", "browser_assistant"),
        default_method="file_transfer",
        official_panel_url="https://isortagim.pazarama.com/",
        api_implemented=False,
    ),
    ChannelSpec(
        slug="getircarsi",
        name="GetirÇarşı",
        supported_methods=("file_transfer", "browser_assistant"),
        default_method="file_transfer",
        official_panel_url="https://panel.getir.com/",
        api_implemented=False,
    ),
)

DEFAULT_REGISTRY = ChannelRegistry(BUILTIN_CHANNELS)
