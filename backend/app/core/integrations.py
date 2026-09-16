from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class IntegrationResult:
    status: str
    external_reference: str | None = None
    message: str | None = None


class AlisstaGateway(Protocol):
    def register_activity(self, activity_id: uuid.UUID) -> IntegrationResult: ...


class NotificationGateway(Protocol):
    def send_link(self, recipient: str, subject: str, url: str) -> IntegrationResult: ...


class RoutePlanner(Protocol):
    def preview_route(self, activity_ids: list[uuid.UUID]) -> IntegrationResult: ...


class ManualAlisstaGateway:
    """Marca la integración como manual hasta contar con API/credenciales aprobadas."""

    def register_activity(self, activity_id: uuid.UUID) -> IntegrationResult:
        return IntegrationResult(
            status="MANUAL_ACTION_REQUIRED",
            external_reference=str(activity_id),
            message="Registrar en ALISSTA y adjuntar la evidencia al expediente.",
        )


class LinkOnlyNotificationGateway:
    """Entrega el enlace al operador sin enviar correo o mensajería automáticamente."""

    def send_link(self, recipient: str, subject: str, url: str) -> IntegrationResult:
        return IntegrationResult(
            status="LINK_READY",
            external_reference=url,
            message=f"Enlace preparado para {recipient}: {subject}",
        )


class PreviewOnlyRoutePlanner:
    """Reserva el contrato de optimización; no ejecuta cambios operativos."""

    def preview_route(self, activity_ids: list[uuid.UUID]) -> IntegrationResult:
        return IntegrationResult(
            status="NOT_CONFIGURED",
            message=f"Optimización pendiente para {len(activity_ids)} actividades.",
        )
