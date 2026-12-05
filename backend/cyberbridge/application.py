"""Compose the service modules without coupling them to a transport."""

from .core.modules import ModuleRegistry
from .services.recover import RecoverModule
from .services.secure import SecureModule
from .services.verify import VerifyModule


def build_registry() -> ModuleRegistry:
    return ModuleRegistry((SecureModule(), VerifyModule(), RecoverModule()))
