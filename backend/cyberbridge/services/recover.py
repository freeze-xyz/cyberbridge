"""Entry point for future incident and recovery guidance services."""

from ..core.modules import ModuleDescriptor
from ._placeholder import PlaceholderModule


class RecoverModule(PlaceholderModule):
    descriptor = ModuleDescriptor("recover", "Recover")
