class AlreadyExistsError(Exception):
    pass


class NotFoundError(Exception):
    pass


class ServiceUnavailableError(Exception):
    pass


class StatusChangeError(Exception):
    pass


class ForbiddenError(Exception):
    pass


class PostClosedError(Exception):
    pass


class RateLimitError(Exception):
    pass
