"""Entry point for future evidence and claim verification services."""

from ..core.modules import ModuleDescriptor
from ._placeholder import PlaceholderModule


class VerifyModule(PlaceholderModule):
    descriptor = ModuleDescriptor("verify", "Verify")
