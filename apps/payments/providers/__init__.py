from .base import Provider, ProviderError  # noqa: F401
from .sandbox import SandboxProvider

REGISTRY = {"sandbox": SandboxProvider}


def get_provider(name):
    try:
        return REGISTRY[name]()
    except KeyError:
        raise ProviderError(f"PSP inconnu : {name}")
