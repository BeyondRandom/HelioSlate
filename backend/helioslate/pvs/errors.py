class PvsError(RuntimeError):
    """Base PVS error."""


class ReadOnlyPolicyError(PvsError):
    """A request violated HelioSlate's read-only safety policy."""


class CertificateNotTrustedError(PvsError):
    """No PVS certificate has been approved."""


class CertificateChangedError(PvsError):
    """The live PVS certificate differs from the approved certificate."""


class AuthenticationError(PvsError):
    """The PVS rejected owner authentication."""

