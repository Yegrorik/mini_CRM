from sqlalchemy import select, func, case
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from typing import List, Optional
import random
from . import models, schemas


# CRUD для операторов
async def create_operator(db: AsyncSession, operator: schemas.OperatorCreate):
    db_operator = models.Operator(**operator.model_dump())
    db.add(db_operator)
    await db.commit()
    await db.refresh(db_operator)
    return db_operator


async def get_operators(db: AsyncSession, skip: int = 0, limit: int = 100):
    result = await db.execute(
        select(models.Operator)
        .offset(skip)
        .limit(limit)
    )
    return result.scalars().all()


async def get_operator(db: AsyncSession, operator_id: int):
    result = await db.execute(
        select(models.Operator)
        .where(models.Operator.id == operator_id)
    )
    return result.scalar_one_or_none()


async def update_operator(db: AsyncSession, operator_id: int, operator_update: schemas.OperatorUpdate):
    db_operator = await get_operator(db, operator_id)
    if not db_operator:
        return None

    update_data = operator_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_operator, field, value)

    await db.commit()
    await db.refresh(db_operator)
    return db_operator


async def delete_operator(db: AsyncSession, operator_id: int):
    db_operator = await get_operator(db, operator_id)
    if not db_operator:
        return False

    await db.delete(db_operator)
    await db.commit()
    return True


# CRUD для лидов
async def get_or_create_lead(db: AsyncSession, lead_data: schemas.LeadCreate):
    # Пытаемся найти лида по external_id
    result = await db.execute(
        select(models.Lead)
        .where(models.Lead.external_id == lead_data.external_id)
    )
    lead = result.scalar_one_or_none()

    if not lead:
        # Создаем нового лида
        lead = models.Lead(**lead_data.model_dump())
        db.add(lead)
        await db.commit()
        await db.refresh(lead)

    return lead


async def get_leads(db: AsyncSession, skip: int = 0, limit: int = 100):
    result = await db.execute(
        select(models.Lead)
        .offset(skip)
        .limit(limit)
    )
    return result.scalars().all()


async def get_lead(db: AsyncSession, lead_id: int):
    result = await db.execute(
        select(models.Lead)
        .where(models.Lead.id == lead_id)
    )
    return result.scalar_one_or_none()


# CRUD для источников
async def create_source(db: AsyncSession, source: schemas.SourceCreate):
    db_source = models.Source(**source.model_dump())
    db.add(db_source)
    await db.commit()
    await db.refresh(db_source)
    return db_source


async def get_sources(db: AsyncSession, skip: int = 0, limit: int = 100):
    result = await db.execute(
        select(models.Source)
        .offset(skip)
        .limit(limit)
    )
    return result.scalars().all()


async def get_source(db: AsyncSession, source_id: int):
    result = await db.execute(
        select(models.Source)
        .where(models.Source.id == source_id)
    )
    return result.scalar_one_or_none()


# Веса операторов для источников
async def set_operator_weight(db: AsyncSession, weight: schemas.WeightCreate):
    # Проверяем, существует ли уже связь
    result = await db.execute(
        select(models.OperatorSourceWeight)
        .where(
            models.OperatorSourceWeight.operator_id == weight.operator_id,
            models.OperatorSourceWeight.source_id == weight.source_id
        )
    )
    existing = result.scalar_one_or_none()

    if existing:
        existing.weight = weight.weight
    else:
        existing = models.OperatorSourceWeight(**weight.model_dump())
        db.add(existing)

    await db.commit()
    await db.refresh(existing)
    return existing


async def get_weights_for_source(db: AsyncSession, source_id: int):
    result = await db.execute(
        select(models.OperatorSourceWeight)
        .where(models.OperatorSourceWeight.source_id == source_id)
        .options(selectinload(models.OperatorSourceWeight.operator))
    )
    return result.scalars().all()


async def get_current_load(db: AsyncSession, operator_id: int) -> int:
    result = await db.execute(
        select(func.count(models.Contact.id))
        .where(
            models.Contact.operator_id == operator_id,
            models.Contact.is_active == True
        )
    )
    return result.scalar()


async def select_operator_for_contact(db: AsyncSession, source_id: int) -> Optional[models.Operator]:
    """Выбор оператора для нового обращения с учетом весов и нагрузки"""
    # Получаем все веса для данного источника с загрузкой операторов
    result = await db.execute(
        select(models.OperatorSourceWeight)
        .where(models.OperatorSourceWeight.source_id == source_id)
        .options(selectinload(models.OperatorSourceWeight.operator))
    )
    weights = result.scalars().all()

    if not weights:
        return None

    # Фильтруем активных операторов с доступной нагрузкой
    available_operators = []
    total_weight = 0

    for weight in weights:
        operator = weight.operator
        if operator and operator.is_active:
            current_load = await get_current_load(db, operator.id)
            if current_load < operator.max_load:
                available_operators.append({
                    'operator': operator,
                    'weight': weight.weight
                })
                total_weight += weight.weight

    if not available_operators:
        return None

    # Выбираем оператора взвешенным случайным образом
    rand_val = random.randint(1, total_weight)
    cumulative_weight = 0

    for item in available_operators:
        cumulative_weight += item['weight']
        if rand_val <= cumulative_weight:
            return item['operator']

    # На всякий случай возвращаем первого
    return available_operators[0]['operator']


# CRUD для обращений
async def create_contact(db: AsyncSession, contact: schemas.ContactCreate):
    # Находим или создаем лида
    lead_data = schemas.LeadCreate(external_id=contact.lead_external_id)
    lead = await get_or_create_lead(db, lead_data)

    # Выбираем оператора
    operator = await select_operator_for_contact(db, contact.source_id)

    # Создаем обращение
    db_contact = models.Contact(
        lead_id=lead.id,
        source_id=contact.source_id,
        operator_id=operator.id if operator else None,
        message=contact.message,
        is_active=True
    )

    db.add(db_contact)
    await db.commit()
    await db.refresh(db_contact)

    # Загружаем связанные данные
    await db.refresh(db_contact, ["lead", "operator"])

    return db_contact


async def get_contacts(db: AsyncSession, skip: int = 0, limit: int = 100):
    result = await db.execute(
        select(models.Contact)
        .offset(skip)
        .limit(limit)
    )
    return result.scalars().all()


async def get_contacts_with_filters(
        db: AsyncSession,
        skip: int = 0,
        limit: int = 100,
        active_only: bool = False,
        source_id: Optional[int] = None,
        operator_id: Optional[int] = None
):
    query = select(models.Contact)

    if active_only:
        query = query.where(models.Contact.is_active == True)

    if source_id:
        query = query.where(models.Contact.source_id == source_id)

    if operator_id:
        query = query.where(models.Contact.operator_id == operator_id)

    query = query.offset(skip).limit(limit)

    result = await db.execute(query)
    return result.scalars().all()


async def get_contact(db: AsyncSession, contact_id: int):
    result = await db.execute(
        select(models.Contact)
        .where(models.Contact.id == contact_id)
    )
    return result.scalar_one_or_none()


async def get_contacts_by_lead(db: AsyncSession, lead_id: int):
    result = await db.execute(
        select(models.Contact)
        .where(models.Contact.lead_id == lead_id)
        .order_by(models.Contact.created_at.desc())
    )
    return result.scalars().all()


async def complete_contact(db: AsyncSession, contact_id: int):
    contact = await get_contact(db, contact_id)
    if not contact:
        return None

    contact.is_active = False
    await db.commit()
    await db.refresh(contact)
    return contact


# Статистика
async def get_distribution_stats(db: AsyncSession):
    """Получить статистику распределения обращений"""
    result = await db.execute(
        select(
            models.Source.id.label('source_id'),
            models.Source.name.label('source_name'),
            models.Operator.id.label('operator_id'),
            models.Operator.name.label('operator_name'),
            func.count(models.Contact.id).label('contact_count')
        )
        .join(models.Contact, models.Contact.source_id == models.Source.id)
        .outerjoin(models.Operator, models.Contact.operator_id == models.Operator.id)
        .group_by(models.Source.id, models.Operator.id)
    )

    return result.all()


async def get_operator_load_stats(db: AsyncSession):
    """Статистика нагрузки операторов"""
    operators = await get_operators(db)

    result = []
    for operator in operators:
        current_load = await get_current_load(db, operator.id)
        load_percentage = (current_load / operator.max_load * 100) if operator.max_load > 0 else 0

        result.append({
            "operator_id": operator.id,
            "operator_name": operator.name,
            "is_active": operator.is_active,
            "max_load": operator.max_load,
            "current_load": current_load,
            "load_percentage": round(load_percentage, 2),
            "available_slots": max(0, operator.max_load - current_load),
            "status": "available" if operator.is_active and current_load < operator.max_load else "unavailable"
        })

    return result


async def get_source_activity_stats(db: AsyncSession, days: int = 7):
    """Активность источников за период"""
    from datetime import datetime, timedelta

    cutoff_date = datetime.utcnow() - timedelta(days=days)

    result = await db.execute(
        select(
            models.Source.id,
            models.Source.name,
            func.count(models.Contact.id).label('total_contacts'),
            func.sum(case((models.Contact.is_active == True, 1), else_=0)).label('active_contacts')
        )
        .join(models.Contact, models.Contact.source_id == models.Source.id)
        .where(models.Contact.created_at >= cutoff_date)
        .group_by(models.Source.id, models.Source.name)
    )

    stats = result.all()

    return [
        {
            "source_id": stat.id,
            "source_name": stat.name,
            "total_contacts": stat.total_contacts,
            "active_contacts": stat.active_contacts or 0,
            "completed_contacts": (stat.total_contacts or 0) - (stat.active_contacts or 0)
        }
        for stat in stats
    ]


async def get_operator_contacts(db: AsyncSession, operator_id: int, active_only: bool = False):
    """Получение всех обращений оператора"""
    query = select(models.Contact).where(models.Contact.operator_id == operator_id)

    if active_only:
        query = query.where(models.Contact.is_active == True)

    result = await db.execute(query)
    return result.scalars().all()


async def delete_weight(db: AsyncSession, weight_id: int):
    """Удаление веса оператора для источника"""
    result = await db.execute(
        select(models.OperatorSourceWeight)
        .where(models.OperatorSourceWeight.id == weight_id)
    )
    weight = result.scalar_one_or_none()

    if not weight:
        return False

    await db.delete(weight)
    await db.commit()
    return True