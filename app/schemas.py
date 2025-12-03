from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime


# Операторы
class OperatorBase(BaseModel):
    name: str
    is_active: bool = True
    max_load: int = 10


class OperatorCreate(OperatorBase):
    pass


class OperatorUpdate(BaseModel):
    name: Optional[str] = None
    is_active: Optional[bool] = None
    max_load: Optional[int] = None


class Operator(OperatorBase):
    id: int
    current_load: int = 0

    class Config:
        from_attributes = True


# Лиды
class LeadBase(BaseModel):
    external_id: str
    email: Optional[str] = None
    phone: Optional[str] = None


class LeadCreate(LeadBase):
    pass


class Lead(LeadBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


# Источники
class SourceBase(BaseModel):
    name: str
    bot_token: Optional[str] = None


class SourceCreate(SourceBase):
    pass


class Source(SourceBase):
    id: int

    class Config:
        from_attributes = True


# Веса операторов для источников
class WeightBase(BaseModel):
    operator_id: int
    source_id: int
    weight: int = 1


class WeightCreate(WeightBase):
    pass


class Weight(WeightBase):
    id: int

    class Config:
        from_attributes = True


# Обращения
class ContactBase(BaseModel):
    lead_external_id: str
    source_id: int
    message: Optional[str] = None


class ContactCreate(ContactBase):
    pass


class Contact(ContactBase):
    id: int
    lead_id: int
    operator_id: Optional[int]
    is_active: bool
    created_at: datetime

    class Config:
        from_attributes = True


class ContactResponse(BaseModel):
    contact: Contact
    operator: Optional[Operator] = None
    lead: Lead


# Статистика
class DistributionStats(BaseModel):
    source_id: int
    source_name: str
    operator_id: Optional[int]
    operator_name: Optional[str]
    contact_count: int