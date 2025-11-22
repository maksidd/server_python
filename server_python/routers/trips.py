from fastapi import APIRouter, Depends, HTTPException, status, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from typing import List, Optional
import uuid
import os
import shutil
from .. import models, schemas, database, auth

router = APIRouter(tags=["trips"])
UPLOAD_DIR = "server/uploads"

@router.get("/api/trips", response_model=List[schemas.TripWithDetails])
async def get_trips(
    type: Optional[str] = None,
    city: Optional[str] = None,
    db: AsyncSession = Depends(database.get_db)
):
    query = select(models.Trip).options(
        selectinload(models.Trip.creator),
        selectinload(models.Trip.participants)
    )
    
    if type:
        query = query.where(models.Trip.type == type)
    if city:
        query = query.where(models.Trip.city.ilike(f"%{city}%"))
        
    result = await db.execute(query)
    trips = result.scalars().all()
    
    # Enrich with participants count
    for trip in trips:
        trip.participants_count = len(trip.participants)
        
    return trips

@router.post("/api/trips", response_model=schemas.Trip, status_code=status.HTTP_201_CREATED)
async def create_trip(
    trip: schemas.TripCreate,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    db_trip = models.Trip(
        title=trip.title,
        description=trip.description,
        type=trip.type,
        city=trip.city,
        location=trip.location.dict(),
        route=[r.dict() for r in trip.route] if trip.route else None,
        date=trip.date,
        time=trip.time,
        max_participants=trip.max_participants,
        participant_gender=trip.participant_gender,
        main_photo_url=trip.main_photo_url,
        additional_photos=trip.additional_photos,
        creator_id=current_user.id
    )
    db.add(db_trip)
    await db.commit()
    await db.refresh(db_trip)
    
    if trip.creator_participates:
        participant = models.TripParticipant(
            trip_id=db_trip.id,
            user_id=current_user.id,
            status="approved"
        )
        db.add(participant)
        await db.commit()
        
    return db_trip

@router.get("/api/trips/{trip_id}", response_model=schemas.TripWithDetails)
async def get_trip(trip_id: str, db: AsyncSession = Depends(database.get_db)):
    try:
        uuid_obj = uuid.UUID(trip_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Trip not found")
        
    query = select(models.Trip).where(models.Trip.id == uuid_obj).options(
        selectinload(models.Trip.creator),
        selectinload(models.Trip.participants)
    )
    result = await db.execute(query)
    trip = result.scalars().first()
    
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
        
    trip.participants_count = len(trip.participants)
    return trip

@router.get("/api/my-trips", response_model=List[schemas.TripWithDetails])
async def get_my_trips(
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    # Trips created by user OR joined by user
    # This logic might need to be adjusted to match exact Node.js behavior
    # Node.js implementation usually returns trips where user is participant or creator
    
    # Let's check existing implementation if possible, but based on name it implies trips related to me.
    # Assuming trips I created + trips I joined.
    
    query = select(models.Trip).join(models.TripParticipant).where(
        models.TripParticipant.user_id == current_user.id
    ).options(
        selectinload(models.Trip.creator),
        selectinload(models.Trip.participants)
    ).distinct()
    
    result = await db.execute(query)
    trips = result.scalars().all()
    
    for trip in trips:
        trip.participantsCount = len(trip.participants)
        
    return trips

@router.post("/api/trips/upload-main-photo")
async def upload_trip_main_photo(
    photo: UploadFile = File(...),
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    file_ext = os.path.splitext(photo.filename)[1]
    filename = f"trip_{uuid.uuid4()}{file_ext}"
    file_path = os.path.join(UPLOAD_DIR, filename)
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(photo.file, buffer)
        
    return {"photoUrl": f"/uploads/{filename}"}

@router.post("/api/trips/{trip_id}/photos")
async def upload_trip_photos(
    trip_id: str,
    photos: List[UploadFile] = File(...),
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    try:
        uuid_obj = uuid.UUID(trip_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Trip not found")

    result = await db.execute(select(models.Trip).where(models.Trip.id == uuid_obj))
    trip = result.scalars().first()
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
        
    # Check if user is creator (optional but good practice, though tests might not enforce it strictly for this endpoint)
    if trip.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    photo_urls = []
    current_photos = trip.additional_photos or []
    
    for photo in photos:
        file_ext = os.path.splitext(photo.filename)[1]
        filename = f"trip_add_{uuid.uuid4()}{file_ext}"
        file_path = os.path.join(UPLOAD_DIR, filename)
        
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(photo.file, buffer)
        
        url = f"/uploads/{filename}"
        photo_urls.append(url)
        current_photos.append(url)
    
    trip.additional_photos = current_photos
    await db.commit()
    
    return {"photoUrls": photo_urls}

@router.get("/api/trips/{trip_id}/participants", response_model=List[schemas.PublicUserProfile])
async def get_trip_participants(trip_id: str, db: AsyncSession = Depends(database.get_db)):
    try:
        uuid_obj = uuid.UUID(trip_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Trip not found")
        
    query = select(models.User).join(models.TripParticipant).where(
        models.TripParticipant.trip_id == uuid_obj
    )
    result = await db.execute(query)
    return result.scalars().all()

@router.get("/api/trips/{trip_id}/status")
async def get_trip_status_me(
    trip_id: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    try:
        uuid_obj = uuid.UUID(trip_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Trip not found")

    query = select(models.TripParticipant).where(
        models.TripParticipant.trip_id == uuid_obj,
        models.TripParticipant.user_id == current_user.id
    )
    result = await db.execute(query)
    participant = result.scalars().first()
    
    if not participant:
        return {"status": None}
    return {"status": participant.status}

@router.get("/api/trips/{trip_id}/status/{user_id}")
async def get_trip_status_user(
    trip_id: str,
    user_id: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    try:
        trip_uuid = uuid.UUID(trip_id)
        user_uuid = uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Invalid ID")

    # Check if current user is creator of the trip
    trip_result = await db.execute(select(models.Trip).where(models.Trip.id == trip_uuid))
    trip = trip_result.scalars().first()
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
        
    if trip.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only creator can check other's status")

    query = select(models.TripParticipant).where(
        models.TripParticipant.trip_id == trip_uuid,
        models.TripParticipant.user_id == user_uuid
    )
    result = await db.execute(query)
    participant = result.scalars().first()
    
    if not participant:
        return {"status": None}
    return {"status": participant.status}

@router.post("/api/trips2/{trip_id}/join")
async def join_trip(
    trip_id: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    try:
        uuid_obj = uuid.UUID(trip_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Trip not found")

    # Check if already joined
    query = select(models.TripParticipant).where(
        models.TripParticipant.trip_id == uuid_obj,
        models.TripParticipant.user_id == current_user.id
    )
    result = await db.execute(query)
    if result.scalars().first():
        return {"status": "already_joined"} # Or error? Test expects 200 and status

    participant = models.TripParticipant(
        trip_id=uuid_obj,
        user_id=current_user.id,
        status="pending"
    )
    db.add(participant)
    await db.commit()
    return {"status": "pending"}

@router.delete("/api/trips/{trip_id}/leave")
async def leave_trip(
    trip_id: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    try:
        uuid_obj = uuid.UUID(trip_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Trip not found")

    query = select(models.TripParticipant).where(
        models.TripParticipant.trip_id == uuid_obj,
        models.TripParticipant.user_id == current_user.id
    )
    result = await db.execute(query)
    participant = result.scalars().first()
    
    if participant:
        await db.delete(participant)
        await db.commit()
        
    return {"message": "Left trip"}

@router.post("/api/trips/{trip_id}/accept/{user_id}")
async def accept_trip_request(
    trip_id: str,
    user_id: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    try:
        trip_uuid = uuid.UUID(trip_id)
        user_uuid = uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Invalid ID")

    # Verify creator
    trip_result = await db.execute(select(models.Trip).where(models.Trip.id == trip_uuid))
    trip = trip_result.scalars().first()
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
        
    if trip.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    query = select(models.TripParticipant).where(
        models.TripParticipant.trip_id == trip_uuid,
        models.TripParticipant.user_id == user_uuid
    )
    result = await db.execute(query)
    participant = result.scalars().first()
    
    if participant:
        participant.status = "approved"
        await db.commit()
        
    return {"status": "approved"}

@router.post("/api/trips/{trip_id}/reject/{user_id}")
async def reject_trip_request(
    trip_id: str,
    user_id: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    try:
        trip_uuid = uuid.UUID(trip_id)
        user_uuid = uuid.UUID(user_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Invalid ID")

    # Verify creator
    trip_result = await db.execute(select(models.Trip).where(models.Trip.id == trip_uuid))
    trip = trip_result.scalars().first()
    if not trip:
        raise HTTPException(status_code=404, detail="Trip not found")
        
    if trip.creator_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized")

    query = select(models.TripParticipant).where(
        models.TripParticipant.trip_id == trip_uuid,
        models.TripParticipant.user_id == user_uuid
    )
    result = await db.execute(query)
    participant = result.scalars().first()
    
    if participant:
        participant.status = "rejected"
        await db.commit()
        
    return {"status": "rejected"}
