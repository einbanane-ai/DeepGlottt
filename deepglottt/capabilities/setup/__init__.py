"""Setup loop capability — DeepGlottt inspecting and changing its own configuration."""

from deepglottt.capabilities.setup.capability import SetupCapability
from deepglottt.capabilities.setup.tools import SETUP_TOOL_NAMES, SETUP_TOOL_TYPES

__all__ = ["SETUP_TOOL_NAMES", "SETUP_TOOL_TYPES", "SetupCapability"]
