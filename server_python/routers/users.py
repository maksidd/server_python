from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from typing import List, Optional
import shutil
import os
import uuid
from .. import models, schemas, database, auth

router = APIRouter(prefix="/api/users", tags=["users"])

UPLOAD_DIR = "server/uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

@router.get("/me", response_model=schemas.UserProfile)
async def read_users_me(current_user: models.User = Depends(auth.get_current_user)):
    return current_user

@router.patch("/profile", response_model=schemas.UserProfile)
async def update_profile(
    profile_update: schemas.UserUpdate,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    update_data = profile_update.dict(exclude_unset=True)
    
    for key, value in update_data.items():
        setattr(current_user, key, value)
    
    await db.commit()
    await db.refresh(current_user)
    return current_user

@router.post("/avatar")
async def upload_avatar(
    avatar: UploadFile = File(...),
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    file_ext = os.path.splitext(avatar.filename)[1]
    filename = f"{uuid.uuid4()}{file_ext}"
    file_path = os.path.join(UPLOAD_DIR, filename)
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(avatar.file, buffer)
    
    url = f"/uploads/{filename}"
    current_user.avatar_url = url
    current_user.avatar_thumbnail_url = url # Simulating thumbnail for now
    
    await db.commit()
    return {"avatarUrl": url, "avatarThumbnailUrl": url}

@router.post("/photos")
async def upload_photos(
    photos: List[UploadFile] = File(...),
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    photo_urls = []
    current_photos = current_user.additional_photos or []
    
    for photo in photos:
        file_ext = os.path.splitext(photo.filename)[1]
        filename = f"{uuid.uuid4()}{file_ext}"
        file_path = os.path.join(UPLOAD_DIR, filename)
        
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(photo.file, buffer)
        
        url = f"/uploads/{filename}"
        photo_urls.append(url)
        current_photos.append(url)
    
    current_user.additional_photos = current_photos
    await db.commit()
    
    return {"photoUrls": photo_urls}

@router.delete("/photos/{filename}")
async def delete_photo(
    filename: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    url = f"/uploads/{filename}"
    if current_user.additional_photos and url in current_user.additional_photos:
        current_user.additional_photos.remove(url)
        # flag_modified(current_user, "additional_photos") # SQLAlchemy might need this for ARRAY
        # But for list replacement it should be fine if we reassign
        current_user.additional_photos = list(current_user.additional_photos)
        await db.commit()
        
        # Optionally delete file from disk
        file_path = os.path.join(UPLOAD_DIR, filename)
        if os.path.exists(file_path):
            os.remove(file_path)
            
        return {"message": "Photo deleted"}
    
    raise HTTPException(status_code=404, detail="Photo not found")

@router.get("/{user_id}", response_model=schemas.PublicUserProfile)
async def get_user_profile(user_id: str, db: AsyncSession = Depends(database.get_db)):
    try:
        uuid_obj = uuid.UUID(user_id)
    except ValueError:
         raise HTTPException(status_code=404, detail="User not found")

    result = await db.execute(select(models.User).where(models.User.id == uuid_obj))
    user = result.scalars().first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return user
