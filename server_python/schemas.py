from pydantic import BaseModel, EmailStr, Field, validator
from typing import List, Optional, Dict, Any, Union
from datetime import datetime, date as date_type, time as time_type
from uuid import UUID

# User Schemas
class UserBase(BaseModel):
    name: str
    email: EmailStr
    role: str = "user"
    status: str = "active"
    gender: Optional[str] = None

class UserCreate(UserBase):
    password: str = Field(min_length=6)

class UserUpdate(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = Field(None, ge=1, le=120)
    city: Optional[str] = None
    phone: Optional[str] = None
    bio: Optional[str] = None
    languages: Optional[List[str]] = None
    additional_photos: Optional[List[str]] = Field(None, alias="additionalPhotos")
    messengers: Optional[Dict[str, str]] = None
    avatar_url: Optional[str] = Field(None, alias="avatarUrl")
    avatar_thumbnail_url: Optional[str] = Field(None, alias="avatarThumbnailUrl")
    gender: Optional[str] = None

class UserProfile(UserBase):
    id: UUID
    age: Optional[int] = None
    city: Optional[str] = None
    phone: Optional[str] = None
    bio: Optional[str] = None
    languages: Optional[List[str]] = None
    additional_photos: Optional[List[str]] = Field(default_factory=list, alias="additionalPhotos")
    messengers: Optional[Dict[str, str]] = None
    avatar_url: Optional[str] = Field(None, alias="avatarUrl")
    avatar_thumbnail_url: Optional[str] = Field(None, alias="avatarThumbnailUrl")
    created_at: datetime = Field(alias="createdAt")

    class Config:
        from_attributes = True
        populate_by_name = True

class PublicUserProfile(UserBase):
    id: UUID
    email: Optional[EmailStr] = Field(None, exclude=True) # Exclude email
    age: Optional[int] = None
    city: Optional[str] = None
    bio: Optional[str] = None
    languages: Optional[List[str]] = None
    additional_photos: Optional[List[str]] = Field(default_factory=list, alias="additionalPhotos")
    avatar_url: Optional[str] = Field(None, alias="avatarUrl")
    avatar_thumbnail_url: Optional[str] = Field(None, alias="avatarThumbnailUrl")
    created_at: datetime = Field(alias="createdAt")

    class Config:
        from_attributes = True
        populate_by_name = True

# Trip Schemas
class Location(BaseModel):
    lat: float
    lng: float

class TripBase(BaseModel):
    title: str
    description: str
    type: str
    city: str
    location: Location
    route: Optional[List[Location]] = None
    date: Optional[date_type] = None
    time: Optional[time_type] = None
    max_participants: int = Field(alias="maxParticipants")
    participant_gender: str = Field(default="any", alias="participantGender")
    main_photo_url: Optional[str] = Field(None, alias="mainPhotoUrl")
    additional_photos: Optional[List[str]] = Field(default_factory=list, alias="additionalPhotos")

class TripCreate(TripBase):
    creator_participates: bool = Field(True, alias="creatorParticipates")

class Trip(TripBase):
    id: UUID
    creator_id: UUID = Field(alias="creatorId")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")

    class Config:
        from_attributes = True
        populate_by_name = True

class TripWithDetails(Trip):
    creator: UserProfile
    participants_count: int = Field(alias="participantsCount")

# Comment Schemas
class CommentBase(BaseModel):
    text: str

class CommentCreate(CommentBase):
    pass

class Comment(CommentBase):
    id: UUID
    trip_id: UUID = Field(alias="tripId")
    user_id: UUID = Field(alias="userId")
    created_at: datetime = Field(alias="createdAt")
    user: Optional[UserProfile] = None # For response with user details

    class Config:
        from_attributes = True
        populate_by_name = True

# Message Schemas
class MessageBase(BaseModel):
    text: str

class MessageCreate(MessageBase):
    receiver_id: UUID = Field(alias="receiverId")
    trip_id: Optional[UUID] = Field(None, alias="tripId")

class Message(MessageBase):
    id: UUID
    sender_id: UUID = Field(alias="senderId")
    receiver_id: UUID = Field(alias="receiverId")
    trip_id: Optional[UUID] = Field(None, alias="tripId")
    is_read: bool = Field(False, alias="isRead")
    created_at: datetime = Field(alias="createdAt")
    sender: Optional[UserProfile] = None

    class Config:
        from_attributes = True
        populate_by_name = True

# Auth Schemas
class Token(BaseModel):
    access_token: str = Field(alias="accessToken")
    token_type: str = Field("bearer", alias="tokenType")

class LoginData(BaseModel):
    email: EmailStr
    password: str

# Chat Schemas
class ChatMessageCreate(BaseModel):
    chat_id: Optional[UUID] = Field(None, alias="chatId")
    receiver_id: Optional[UUID] = Field(None, alias="receiverId") # For creating new chat via message
    trip_id: Optional[UUID] = Field(None, alias="tripId")
    text: str
    type: str = "general"

class ChatMessage(BaseModel):
    id: UUID
    chat_id: UUID = Field(alias="chatId")
    sender_id: Optional[UUID] = Field(None, alias="senderId")
    text: str
    type: str
    trip_id: Optional[UUID] = Field(None, alias="tripId")
    created_at: datetime = Field(alias="createdAt")
    sender: Optional[UserProfile] = None

    class Config:
        from_attributes = True
        populate_by_name = True

class ChatConversationSource(BaseModel):
    type: str
    chat_id: UUID = Field(alias="chatId")
    other_user_id: Optional[UUID] = Field(None, alias="otherUserId")
    name: Optional[str] = None
    avatar_url: Optional[str] = Field(None, alias="avatarUrl")
    avatar_thumbnail_url: Optional[str] = Field(None, alias="avatarThumbnailUrl")
    trip_id: Optional[UUID] = Field(None, alias="tripId")
    photo_url: Optional[str] = Field(None, alias="photoUrl")

class ChatConversation(BaseModel):
    chat_id: UUID = Field(alias="chatId")
    type: str
    status: str
    source: ChatConversationSource
    last_message: Optional[ChatMessage] = Field(None, alias="lastMessage")
    unread_count: int = Field(alias="unreadCount")

class ChatConversationBuckets(BaseModel):
    requested: List[ChatConversation]
    private: List[ChatConversation]
    public: List[ChatConversation]
    archived: List[ChatConversation]

# Static Data Schemas
class TripType(BaseModel):
    id: str
    ordering: int

    class Config:
        from_attributes = True

class City(BaseModel):
    id: int
    name: str
    priority: int

    class Config:
        from_attributes = True

# Favorite Schemas
class Favorite(BaseModel):
    id: UUID
    user_id: UUID = Field(alias="userId")
    trip_id: UUID = Field(alias="tripId")
    created_at: datetime = Field(alias="createdAt")
    trip: Optional[TripWithDetails] = None

    class Config:
        from_attributes = True
        populate_by_name = True
