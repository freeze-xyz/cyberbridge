"""Entry point for future defensive posture services."""

from ..core.modules import ModuleDescriptor
from ._placeholder import PlaceholderModule


class SecureModule(PlaceholderModule):
    descriptor = ModuleDescriptor("secure", "Secure")
