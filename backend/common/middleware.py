from django.http import JsonResponse


class RejectNullBytesMiddleware:
    """
    PostgreSQL cannot store the NUL character (\\x00): it makes the query fail with a 500. A person
    can only get one into a field on purpose, so the request is refused before it reaches a view.
    (Text fields read with as_text() also drop it, which covers form uploads.)
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if self._has_nul(request):
            return JsonResponse({"error": "El texto contiene caracteres no permitidos."}, status=400)
        return self.get_response(request)

    @staticmethod
    def _has_nul(request):
        for key, values in request.GET.lists():
            if "\x00" in key or any("\x00" in v for v in values):
                return True
        if request.content_type == "application/json":
            body = request.body
            return b"\x00" in body or b"\\u0000" in body.lower()
        return False
