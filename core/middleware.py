import logging

from django.db import IntegrityError
from django.shortcuts import render

logger = logging.getLogger(__name__)


class FriendlyIntegrityErrorMiddleware:
    """Turn an uncaught database conflict into a clear page instead of a 500."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if not isinstance(exception, IntegrityError):
            return None
        logger.error('Unhandled integrity error on %s', request.path, exc_info=exception)
        return render(request, '409.html', status=409)
