"""Package-specific failures."""


class CCP13Error(Exception):
    """Base class for expected CCP13 failures."""


class FileFormatError(CCP13Error):
    """Input data does not conform to a supported CCP13 format."""


class ConfigurationError(CCP13Error):
    """Configuration is incomplete or internally inconsistent."""


class NumericalError(CCP13Error):
    """A numerical method could not produce a usable result."""

