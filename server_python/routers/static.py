from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from .. import models, schemas, database

router = APIRouter(tags=["static"])

@router.get("/api/trip-types", response_model=list[schemas.TripType])
async def get_trip_types(db: AsyncSession = Depends(database.get_db)):
    result = await db.execute(select(models.TripType).order_by(models.TripType.ordering))
    return result.scalars().all()

@router.get("/api/cities", response_model=list[schemas.City])
async def get_cities(q: str = "", db: AsyncSession = Depends(database.get_db)):
    query = select(models.City).order_by(models.City.priority.desc())
    if q:
        query = query.where(models.City.name.ilike(f"%{q}%"))
    
    result = await db.execute(query)
    return result.scalars().all()
