from abc import ABC, abstractmethod

from app.models.entities import Clinic, Patient


class CRMProvider(ABC):
    @abstractmethod
    async def push_lead(self, clinic: Clinic, patient: Patient) -> None:
        raise NotImplementedError


class NoopCRMProvider(CRMProvider):
    async def push_lead(self, clinic: Clinic, patient: Patient) -> None:
        return None
