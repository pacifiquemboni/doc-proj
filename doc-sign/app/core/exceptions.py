"""
Domain exception hierarchy.

All custom exceptions inherit from DocSignException so callers can catch
the base class for broad handling, or specific subclasses for precise control.
HTTP mapping happens in the service layer (via FastAPI HTTPException), never here.
"""


class DocSignException(Exception):
    """Base for all DocSign domain errors."""


class DocumentNotFoundException(DocSignException):
    """Raised when a document record cannot be found."""


class InvalidPDFException(DocSignException):
    """Raised when a file fails PDF validation (wrong type, bad magic bytes)."""


class CorruptedPDFException(DocSignException):
    """Raised when a PDF cannot be opened or parsed by the PDF engine."""


class EncryptedPDFException(DocSignException):
    """Raised when a PDF is password-protected."""


class PageNotFoundException(DocSignException):
    """Raised when a requested page number does not exist in the document."""


class InvalidPageNumberException(DocSignException):
    """Raised when a page number is out of range or logically invalid."""


class StorageFailureException(DocSignException):
    """Raised when a file-system operation (read/write/delete) fails."""


class ThumbnailGenerationFailureException(DocSignException):
    """Raised when thumbnail rendering fails for a page."""


class InvalidRotationException(DocSignException):
    """Raised when a rotation value is not a multiple of 90."""


class ReorderValidationException(DocSignException):
    """Raised when a reorder payload does not contain all current page numbers."""


class SignatureNotFoundException(DocSignException):
    """Raised when a signature record cannot be found."""


class FieldAlreadySignedException(DocSignException):
    """Raised when a signature field already has a signature applied."""


class InvalidImageException(DocSignException):
    """Raised when an uploaded image cannot be processed."""


class FontNotFoundException(DocSignException):
    """Raised when a requested font is not available for typed signature rendering."""


class SignedDocumentNotFoundException(DocSignException):
    """Raised when a signed_documents record cannot be found."""


class SignatureStampingException(DocSignException):
    """Raised when stamping a signature image onto a PDF page fails."""


class SessionNotFoundException(DocSignException):
    """Raised when a signing session record cannot be found."""


class RecipientNotFoundException(DocSignException):
    """Raised when a recipient record cannot be found."""


class InvalidSessionStateException(DocSignException):
    """Raised when an operation is invalid for the session's current status."""


class InvalidTokenException(DocSignException):
    """Raised when a signing token is missing, expired, or revoked."""


class DuplicateRecipientException(DocSignException):
    """Raised when the same email address is added to a session twice."""
