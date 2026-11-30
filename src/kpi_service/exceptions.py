"""Errors that kpi-service raises on purpose."""


class KpiError(Exception):
    """Base class for every error this package raises deliberately."""


class DataFileError(KpiError):
    """A data file is missing or can't be read."""


class InvalidDataError(KpiError):
    """A data file exists but contains a row we can't use."""
