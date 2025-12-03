from fastapi import FastAPI, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List, Optional
from . import crud, schemas, models, database
from .database import engine, get_db
from datetime import datetime
import random

app = FastAPI(
    title="Mini CRM для распределения лидов",
    description="Система автоматического распределения обращений лидов между операторами",
    version="1.0.0"
)


# Операторы
@app.post("/operators/", response_model=schemas.Operator, tags=["Операторы"])
async def create_operator(
        operator: schemas.OperatorCreate,
        db: AsyncSession = Depends(get_db)
):
    """Создание нового оператора"""
    return await crud.create_operator(db=db, operator=operator)


@app.get("/operators/", response_model=List[schemas.Operator], tags=["Операторы"])
async def read_operators(
        skip: int = Query(0, ge=0, description="Сколько записей пропустить"),
        limit: int = Query(100, le=100, description="Максимальное количество записей"),
        active_only: bool = Query(False, description="Только активные операторы"),
        db: AsyncSession = Depends(get_db)
):
    """Получение списка операторов"""
    operators = await crud.get_operators(db, skip=skip, limit=limit)

    if active_only:
        operators = [op for op in operators if op.is_active]

    # Добавляем текущую нагрузку
    result = []
    for operator in operators:
        operator_dict = {**operator.__dict__}
        operator_dict['current_load'] = await crud.get_current_load(db, operator.id)
        result.append(schemas.Operator(**operator_dict))
    return result


@app.get("/operators/{operator_id}", response_model=schemas.Operator, tags=["Операторы"])
async def read_operator(
        operator_id: int,
        db: AsyncSession = Depends(get_db)
):
    """Получение информации об операторе по ID"""
    operator = await crud.get_operator(db, operator_id)
    if operator is None:
        raise HTTPException(status_code=404, detail="Operator not found")

    operator_dict = {**operator.__dict__}
    operator_dict['current_load'] = await crud.get_current_load(db, operator.id)
    return schemas.Operator(**operator_dict)


@app.put("/operators/{operator_id}", response_model=schemas.Operator, tags=["Операторы"])
async def update_operator(
        operator_id: int,
        operator_update: schemas.OperatorUpdate,
        db: AsyncSession = Depends(get_db)
):
    """Обновление информации об операторе"""
    operator = await crud.update_operator(db, operator_id, operator_update)
    if operator is None:
        raise HTTPException(status_code=404, detail="Operator not found")

    operator_dict = {**operator.__dict__}
    operator_dict['current_load'] = await crud.get_current_load(db, operator.id)
    return schemas.Operator(**operator_dict)


@app.delete("/operators/{operator_id}", tags=["Операторы"])
async def delete_operator(
        operator_id: int,
        db: AsyncSession = Depends(get_db)
):
    """Удаление оператора"""
    success = await crud.delete_operator(db, operator_id)
    if not success:
        raise HTTPException(status_code=404, detail="Operator not found")
    return {"message": "Operator deleted successfully"}


@app.get("/operators/{operator_id}/contacts", tags=["Операторы"])
async def get_operator_contacts(
        operator_id: int,
        active_only: bool = Query(False, description="Только активные обращения"),
        db: AsyncSession = Depends(get_db)
):
    """Получение всех обращений оператора"""
    operator = await crud.get_operator(db, operator_id)
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")

    contacts = await crud.get_operator_contacts(db, operator_id, active_only)
    return contacts


# Источники
@app.post("/sources/", response_model=schemas.Source, tags=["Источники"])
async def create_source(
        source: schemas.SourceCreate,
        db: AsyncSession = Depends(get_db)
):
    """Создание нового источника (бота)"""
    return await crud.create_source(db=db, source=source)


@app.get("/sources/", response_model=List[schemas.Source], tags=["Источники"])
async def read_sources(
        skip: int = Query(0, ge=0, description="Сколько записей пропустить"),
        limit: int = Query(100, le=100, description="Максимальное количество записей"),
        db: AsyncSession = Depends(get_db)
):
    """Получение списка источников"""
    return await crud.get_sources(db, skip=skip, limit=limit)


@app.get("/sources/{source_id}", response_model=schemas.Source, tags=["Источники"])
async def read_source(
        source_id: int,
        db: AsyncSession = Depends(get_db)
):
    """Получение информации об источнике по ID"""
    source = await crud.get_source(db, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    return source


# Настройка весов распределения
@app.post("/weights/", response_model=schemas.Weight, tags=["Распределение"])
async def set_weight(
        weight: schemas.WeightCreate,
        db: AsyncSession = Depends(get_db)
):
    """Установка веса оператора для источника"""
    # Проверяем существование оператора и источника
    operator = await crud.get_operator(db, weight.operator_id)
    if not operator:
        raise HTTPException(status_code=404, detail="Operator not found")

    source = await crud.get_source(db, weight.source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    return await crud.set_operator_weight(db=db, weight=weight)


@app.get("/sources/{source_id}/weights/", tags=["Распределение"])
async def get_source_weights(
        source_id: int,
        db: AsyncSession = Depends(get_db)
):
    """Получение всех весов для источника"""
    source = await crud.get_source(db, source_id)
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")

    weights = await crud.get_weights_for_source(db, source_id)

    # Добавляем информацию об операторах
    result = []
    for weight in weights:
        operator = weight.operator
        if operator:
            operator_dict = {**operator.__dict__}
            operator_dict['current_load'] = await crud.get_current_load(db, operator.id)
            result.append({
                "weight": weight.weight,
                "operator": schemas.Operator(**operator_dict),
                "is_available": operator.is_active and operator_dict['current_load'] < operator.max_load
            })

    return {
        "source_id": source_id,
        "source_name": source.name,
        "weights": result
    }


@app.delete("/weights/{weight_id}", tags=["Распределение"])
async def delete_weight(
        weight_id: int,
        db: AsyncSession = Depends(get_db)
):
    """Удаление веса оператора для источника"""
    success = await crud.delete_weight(db, weight_id)
    if not success:
        raise HTTPException(status_code=404, detail="Weight not found")
    return {"message": "Weight deleted successfully"}


# Лиды
@app.post("/leads/", response_model=schemas.Lead, tags=["Лиды"])
async def create_lead(
        lead: schemas.LeadCreate,
        db: AsyncSession = Depends(get_db)
):
    """Создание нового лида (вручную)"""
    # Проверяем, существует ли лид с таким external_id
    existing_lead = await crud.get_or_create_lead(db, lead)

    if existing_lead and existing_lead.id:
        raise HTTPException(
            status_code=400,
            detail=f"Lead with external_id '{lead.external_id}' already exists"
        )

    db_lead = models.Lead(**lead.model_dump())
    db.add(db_lead)
    await db.commit()
    await db.refresh(db_lead)
    return db_lead


@app.get("/leads/", response_model=List[schemas.Lead], tags=["Лиды"])
async def read_leads(
        skip: int = Query(0, ge=0, description="Сколько записей пропустить"),
        limit: int = Query(100, le=100, description="Максимальное количество записей"),
        db: AsyncSession = Depends(get_db)
):
    """Получение списка лидов"""
    return await crud.get_leads(db, skip=skip, limit=limit)


@app.get("/leads/{lead_id}", response_model=schemas.Lead, tags=["Лиды"])
async def read_lead(
        lead_id: int,
        db: AsyncSession = Depends(get_db)
):
    """Получение информации о лиде по ID"""
    lead = await crud.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")
    return lead


# Обращения (контакты)
@app.post("/contacts/", response_model=schemas.ContactResponse, tags=["Обращения"])
async def create_contact(
        contact: schemas.ContactCreate,
        db: AsyncSession = Depends(get_db)
):
    """
    Создание нового обращения (основной эндпоинт для распределения)

    Автоматически:
    1. Находит или создает лида по external_id
    2. Выбирает оператора по правилам распределения
    3. Создает обращение
    """
    # Проверяем существование источника
    source = await crud.get_source(db, contact.source_id)
    if not source:
        raise HTTPException(status_code=404, detail=f"Source with id {contact.source_id} not found")

    db_contact = await crud.create_contact(db=db, contact=contact)

    # Получаем данные оператора
    operator = None
    if db_contact.operator_id:
        operator = await crud.get_operator(db, db_contact.operator_id)
        if operator:
            operator_dict = {**operator.__dict__}
            operator_dict['current_load'] = await crud.get_current_load(db, operator.id)
            operator = schemas.Operator(**operator_dict)

    # Создаем ответ
    response = schemas.ContactResponse(
        contact=schemas.Contact.model_validate(db_contact),
        operator=operator,
        lead=schemas.Lead.model_validate(db_contact.lead)
    )

    return response


@app.get("/contacts/", response_model=List[schemas.Contact], tags=["Обращения"])
async def read_contacts(
        skip: int = Query(0, ge=0, description="Сколько записей пропустить"),
        limit: int = Query(100, le=100, description="Максимальное количество записей"),
        active_only: bool = Query(False, description="Только активные обращения"),
        source_id: Optional[int] = Query(None, description="Фильтр по источнику"),
        operator_id: Optional[int] = Query(None, description="Фильтр по оператору"),
        db: AsyncSession = Depends(get_db)
):
    """Получение списка обращений с фильтрами"""
    contacts = await crud.get_contacts_with_filters(
        db,
        skip=skip,
        limit=limit,
        active_only=active_only,
        source_id=source_id,
        operator_id=operator_id
    )
    return contacts


@app.get("/contacts/{contact_id}", response_model=schemas.Contact, tags=["Обращения"])
async def read_contact(
        contact_id: int,
        db: AsyncSession = Depends(get_db)
):
    """Получение информации об обращении по ID"""
    contact = await crud.get_contact(db, contact_id)
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")
    return contact


@app.patch("/contacts/{contact_id}/complete", tags=["Обращения"])
async def complete_contact(
        contact_id: int,
        db: AsyncSession = Depends(get_db)
):
    """Завершение обращения (перевод в неактивное состояние)"""
    contact = await crud.complete_contact(db, contact_id)
    if not contact:
        raise HTTPException(status_code=404, detail="Contact not found")

    return {
        "message": "Contact completed successfully",
        "contact_id": contact_id,
        "is_active": False
    }


@app.get("/leads/{lead_id}/contacts/", tags=["Лиды"])
async def read_lead_contacts(
        lead_id: int,
        db: AsyncSession = Depends(get_db)
):
    """Получение всех обращений конкретного лида"""
    lead = await crud.get_lead(db, lead_id)
    if not lead:
        raise HTTPException(status_code=404, detail="Lead not found")

    contacts = await crud.get_contacts_by_lead(db, lead_id)
    return {
        "lead": schemas.Lead.model_validate(lead),
        "contacts": [schemas.Contact.model_validate(contact) for contact in contacts],
        "total_contacts": len(contacts),
        "active_contacts": len([c for c in contacts if c.is_active])
    }


# Статистика и аналитика
@app.get("/stats/distribution/", tags=["Статистика"])
async def get_distribution_stats(
        source_id: Optional[int] = Query(None, description="Фильтр по источнику"),
        operator_id: Optional[int] = Query(None, description="Фильтр по оператору"),
        db: AsyncSession = Depends(get_db)
):
    """Статистика распределения обращений"""
    stats = await crud.get_distribution_stats(db)

    # Фильтруем результаты если нужно
    if source_id:
        stats = [s for s in stats if s.source_id == source_id]
    if operator_id:
        stats = [s for s in stats if s.operator_id == operator_id]

    # Группируем результаты
    grouped_stats = {}
    for stat in stats:
        key = f"{stat.source_id}_{stat.operator_id or 'unassigned'}"
        if key not in grouped_stats:
            grouped_stats[key] = {
                "source_id": stat.source_id,
                "source_name": stat.source_name,
                "operator_id": stat.operator_id,
                "operator_name": stat.operator_name or "Не назначен",
                "contact_count": 0
            }
        grouped_stats[key]["contact_count"] += stat.contact_count

    return list(grouped_stats.values())


@app.get("/stats/operators/load/", tags=["Статистика"])
async def get_operators_load(
        db: AsyncSession = Depends(get_db)
):
    """Текущая нагрузка операторов"""
    return await crud.get_operator_load_stats(db)


@app.get("/stats/sources/activity/", tags=["Статистика"])
async def get_sources_activity(
        days: int = Query(7, ge=1, le=365, description="Количество дней для анализа"),
        db: AsyncSession = Depends(get_db)
):
    """Активность источников за период"""
    return await crud.get_source_activity_stats(db, days)


# Тестовые данные и утилиты
@app.post("/test/setup/", tags=["Тестирование"])
async def setup_test_data(
        db: AsyncSession = Depends(get_db)
):
    """Создание тестовых данных для демонстрации"""
    # Очищаем существующие данные (осторожно!)
    await db.execute(models.Contact.__table__.delete())
    await db.execute(models.OperatorSourceWeight.__table__.delete())
    await db.execute(models.Operator.__table__.delete())
    await db.execute(models.Source.__table__.delete())
    await db.execute(models.Lead.__table__.delete())
    await db.commit()

    # Создаем операторов
    operators = []
    for i in range(1, 4):
        operator = models.Operator(
            name=f"Оператор {i}",
            is_active=True,
            max_load=random.randint(5, 15)
        )
        db.add(operator)
        operators.append(operator)

    await db.commit()
    await db.refresh(operator)

    # Создаем источники
    sources = []
    source_names = ["Telegram Bot", "WhatsApp Bot", "VK Bot", "Website Chat"]
    for name in source_names:
        source = models.Source(
            name=name,
            bot_token=f"bot_token_{name.lower().replace(' ', '_')}"
        )
        db.add(source)
        sources.append(source)

    await db.commit()
    await db.refresh(source)

    # Назначаем веса операторам для источников
    for source in sources:
        for operator in operators:
            weight = models.OperatorSourceWeight(
                operator_id=operator.id,
                source_id=source.id,
                weight=random.randint(1, 10) * 10
            )
            db.add(weight)

    await db.commit()

    return {
        "message": "Test data created successfully",
        "operators_created": len(operators),
        "sources_created": len(sources),
        "weights_created": len(operators) * len(sources)
    }


@app.get("/test/distribution/simulate/", tags=["Тестирование"])
async def simulate_distribution(
        requests_count: int = Query(10, ge=1, le=100, description="Количество тестовых запросов"),
        db: AsyncSession = Depends(get_db)
):
    """Симуляция распределения нескольких обращений"""
    sources = await crud.get_sources(db)
    if not sources:
        raise HTTPException(status_code=400, detail="No sources found. Run /test/setup/ first")

    results = []
    for i in range(requests_count):
        source = random.choice(sources)
        contact_data = schemas.ContactCreate(
            lead_external_id=f"test_client_{random.randint(1000, 9999)}",
            source_id=source.id,
            message=f"Test message {i + 1} from {source.name}"
        )

        try:
            db_contact = await crud.create_contact(db, contact_data)

            # Получаем оператора для ответа
            operator = None
            if db_contact.operator_id:
                operator = await crud.get_operator(db, db_contact.operator_id)

            results.append({
                "request": i + 1,
                "lead_external_id": contact_data.lead_external_id,
                "source": source.name,
                "operator_assigned": operator.name if operator else None,
                "operator_load": await crud.get_current_load(db, operator.id) if operator else None
            })
        except Exception as e:
            results.append({
                "request": i + 1,
                "lead_external_id": contact_data.lead_external_id,
                "source": source.name,
                "error": str(e)
            })

    return {
        "total_requests": requests_count,
        "successful": len([r for r in results if 'error' not in r]),
        "failed": len([r for r in results if 'error' in r]),
        "results": results
    }


# Корневой эндпоинт
@app.get("/", tags=["Информация"])
async def read_root():
    """Информация о API"""
    return {
        "service": "Mini CRM для распределения лидов",
        "version": "1.0.0",
        "description": "Система автоматического распределения обращений между операторами",
        "documentation": "/docs",
        "endpoints": {
            "operators": "/operators/",
            "sources": "/sources/",
            "leads": "/leads/",
            "contacts": "/contacts/",
            "distribution": "/weights/",
            "statistics": "/stats/",
            "testing": "/test/"
        }
    }


@app.get("/health", tags=["Информация"])
async def health_check():
    """Проверка работоспособности сервиса"""
    return {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "service": "mini-crm"
    }