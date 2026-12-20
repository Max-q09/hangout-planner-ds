"""W2's public errors also work without either W3 package."""


class ApiError(Exception):
    code, http_status = "internal", 500

    def __init__(self, message, *, code=None):
        super().__init__(message)
        if code:
            self.code = code


class ConflictError(ApiError):
    code, http_status = "conflict", 409


class InvalidInputError(ApiError):
    code, http_status = "invalid_input", 422


class NotFoundError(ApiError):
    code, http_status = "not_found", 404


class W3Required(ApiError):
    code, http_status = "w3_required", 501
