"""Contrato de la verificación facial y selección del servicio real."""

import os
from dataclasses import dataclass
from typing import Protocol

from dotenv import load_dotenv


@dataclass(frozen=True)
class AuthResult:
    permitted: bool
    name: str = ""
    can_manage_users: bool = False
    message: str = ""


class IdentityService(Protocol):
    def user_exists(self, user_id: str) -> bool: ...

    def verify(self, user_id: str, image_jpeg: bytes) -> AuthResult: ...

    def register(self, user_id: str, name: str, image_jpeg: bytes, *, can_manage_users: bool = False) -> None: ...


class ServiceNotConfigured(RuntimeError):
    pass


class UnconfiguredIdentityService:
    """Nunca concede acceso ni crea usuarios sin consultar Azure."""

    def user_exists(self, user_id: str) -> bool:
        raise ServiceNotConfigured("Configura Azure Face y Azure SQL en .env.")

    def verify(self, user_id: str, image_jpeg: bytes) -> AuthResult:
        raise ServiceNotConfigured("Configura Azure Face y Azure SQL en .env.")

    def register(self, user_id: str, name: str, image_jpeg: bytes, *, can_manage_users: bool = False) -> None:
        raise ServiceNotConfigured("Configura Azure Face y Azure SQL en .env.")


def create_identity_service() -> IdentityService:
    load_dotenv()
    backend = os.getenv("FACE_BACKEND", "azure").lower()
    needed = ("AZURE_FACE_ENDPOINT", "AZURE_FACE_KEY", "AZURE_SQL_CONNECTION_STRING")
    missing = [key for key in needed if not os.getenv(key)]
    if missing:
        return UnconfiguredIdentityService()
    if backend == "hybrid":
        from hybrid_service import HybridIdentityService
        return HybridIdentityService.from_environment()
    from azure_service import AzureIdentityService
    return AzureIdentityService.from_environment()
