"""Registered read adapters and modular four-method connection registry."""
from .base import ConfigurationError, ReadAdapter
from .connections import (
    CONNECTION_METHODS,
    DEFAULT_REGISTRY,
    METHOD_LABELS,
    ChannelRegistry,
    ChannelSpec,
    SecurityBoundaryError,
    reject_sensitive_fields,
    validate_method,
    validate_official_panel_url,
)
from .trendyol import TrendyolAdapter
from .hepsiburada import HepsiburadaAdapter
from .amazon import AmazonAdapter
from .ciceksepeti import CiceksepetiAdapter
from .file_bridge import BRIDGES

# Only actual HTTP implementations; bridges are deliberately separate.
IMPLEMENTED = {"Trendyol": TrendyolAdapter, "Hepsiburada": HepsiburadaAdapter,
               "Amazon": AmazonAdapter, "Çiçeksepeti": CiceksepetiAdapter}
CHANNELS = {"trendyol":"Trendyol", "hepsiburada":"Hepsiburada", "amazon":"Amazon",
            "ciceksepeti":"Çiçeksepeti", "pazarama":"Pazarama", "getircarsi":"GetirÇarşı"}

def adapter_status(channel):
    return {"Trendyol":"Trendyol V2 GET adaptörü · canlı doğrulanmadı",
            "Hepsiburada":"Hepsiburada MPOP/OMS GET adaptörü · canlı doğrulanmadı",
            "Amazon":"Amazon TR SP-API okuma adaptörü · canlı doğrulanmadı",
            "Çiçeksepeti":"Çiçeksepeti ürün/sipariş okuma adaptörü · canlı doğrulanmadı",
            "Pazarama":"Yerel dosya köprüsü · API sözleşmesi bekleniyor",
            "GetirÇarşı":"Yerel dosya köprüsü · API sözleşmesi bekleniyor"}.get(
                channel,"API adaptörü henüz uygulanmadı")

def channel_spec(channel):
    return DEFAULT_REGISTRY.resolve(channel)

def create_adapter(channel,environment):
    if channel in BRIDGES:
        raise ConfigurationError("Bu kanalın canlı API sözleşmesi doğrulanmadı; yalnız yerel dosya köprüsü.")
    adapter=IMPLEMENTED.get(channel)
    if adapter is None:
        raise ConfigurationError("Bu pazaryerinin API adaptörü henüz uygulanmadı.")
    return adapter.from_env(environment)
