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


class RateLimitError(Exception):
    pass


class ContentBlockedError(Exception):
    pass
