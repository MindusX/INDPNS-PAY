class ProviderError(Exception):
    pass


class Provider:
    """Contrat d'un adaptateur PSP. Le cœur métier ne connaît que cette interface."""
    name = "base"

    def create_session(self, payment):
        """Retourne {"provider_ref": str, "checkout_url": str}."""
        raise NotImplementedError

    def verify_event(self, body: bytes, signature: str) -> dict:
        """Vérifie la signature du webhook PSP et retourne l'événement normalisé :
        {"id", "type": "payment.succeeded|payment.failed", "payment_id", "provider_ref", "failure_code", "created"}"""
        raise NotImplementedError

    def refund(self, payment, amount):
        """Demande un remboursement chez le PSP. Retourne True si accepté."""
        raise NotImplementedError
