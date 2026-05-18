class GlobalExceptionMiddleware:

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            return self.get_response(request)

        except Exception as e:
            import traceback
            print("🔥 GLOBAL ERROR:", str(e))
            traceback.print_exc()

            from django.http import JsonResponse

            return JsonResponse({
                "session_id": None,
                "question": "",
                "sql": "",
                "results": [],
                "answer": "⚠️ A server error occurred. Please try again."
            }, status=200)