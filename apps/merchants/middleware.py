from django.shortcuts import redirect


class RequireMerchantMiddleware:
    """Un utilisateur connecté sans profil marchand (ex. 1re connexion Google) doit finir l'onboarding."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        u = request.user
        if u.is_authenticated and request.path.startswith("/dashboard/") and not hasattr(u, "merchant"):
            return redirect("onboarding")
        return self.get_response(request)
