from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
import uuid
from .. import models, schemas, database, auth

router = APIRouter(tags=["favorites"])

@router.get("/api/favorites", response_model=list[schemas.Favorite])
async def get_favorites(
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    query = select(models.Favorite).where(
        models.Favorite.user_id == current_user.id
    ).options(
        selectinload(models.Favorite.trip).selectinload(models.Trip.creator),
        selectinload(models.Favorite.trip).selectinload(models.Trip.participants)
    )
    result = await db.execute(query)
    favorites = result.scalars().all()
    
    # Enrich trip with participants count
    for fav in favorites:
        if fav.trip:
            fav.trip.participants_count = len(fav.trip.participants or [])
            
    return favorites

@router.post("/api/favorites/{trip_id}", status_code=status.HTTP_201_CREATED)
async def add_to_favorites(
    trip_id: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    try:
        uuid_obj = uuid.UUID(trip_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Trip not found")
        
    # Check if trip exists
    trip_result = await db.execute(select(models.Trip).where(models.Trip.id == uuid_obj))
    if not trip_result.scalars().first():
        raise HTTPException(status_code=404, detail="Trip not found")
        
    # Check if already favorite
    query = select(models.Favorite).where(
        models.Favorite.user_id == current_user.id,
        models.Favorite.trip_id == uuid_obj
    )
    result = await db.execute(query)
    if result.scalars().first():
        return {"message": "Already in favorites"}
        
    favorite = models.Favorite(user_id=current_user.id, trip_id=uuid_obj)
    db.add(favorite)
    await db.commit()
    return {"message": "Added to favorites"}

@router.delete("/api/favorites/{trip_id}")
async def remove_from_favorites(
    trip_id: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    try:
        uuid_obj = uuid.UUID(trip_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Trip not found")
        
    query = select(models.Favorite).where(
        models.Favorite.user_id == current_user.id,
        models.Favorite.trip_id == uuid_obj
    )
    result = await db.execute(query)
    favorite = result.scalars().first()
    
    if favorite:
        await db.delete(favorite)
        await db.commit()
        
    return {"message": "Removed from favorites"}

@router.get("/api/favorites/{trip_id}/status")
async def get_favorite_status(
    trip_id: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    try:
        uuid_obj = uuid.UUID(trip_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Trip not found")
        
    query = select(models.Favorite).where(
        models.Favorite.user_id == current_user.id,
        models.Favorite.trip_id == uuid_obj
    )
    result = await db.execute(query)
    is_favorite = result.scalars().first() is not None
    
    return {"isFavorite": is_favorite}
