class BackendError(Exception):
    status = 500
    code = "INTERNAL_ERROR"
    public_message = "An unexpected error occurred"

    def __init__(self, message: str | None = None, *, details: list[dict] | None = None):
        super().__init__(message or self.public_message)
        self.message = message or self.public_message
        self.details = details or []


class InvalidRequest(BackendError):
    status = 400
    code = "INVALID_REQUEST"
    public_message = "The request is invalid"


class Unauthorized(BackendError):
    status = 401
    code = "UNAUTHORIZED"
    public_message = "A valid access token is required"


class Forbidden(BackendError):
    status = 403
    code = "FORBIDDEN"
    public_message = "You do not have access to this resource"


class NotFound(BackendError):
    status = 404
    code = "NOT_FOUND"
    public_message = "The requested resource was not found"


class Conflict(BackendError):
    status = 409
    code = "CONFLICT"
    public_message = "The request conflicts with the current resource state"


class ValidationFailed(BackendError):
    status = 422
    code = "VALIDATION_FAILED"
    public_message = "Business validation failed"


class IntegrationUnavailable(BackendError):
    status = 503
    code = "INTEGRATION_UNAVAILABLE"
    public_message = "A required service is temporarily unavailable"
