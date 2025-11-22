from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy.orm import selectinload
from sqlalchemy import or_, and_, func
import uuid
from typing import List, Optional
from .. import models, schemas, database, auth

router = APIRouter(tags=["messages"])

@router.post("/api/messages", response_model=schemas.ChatMessage, status_code=status.HTTP_201_CREATED)
async def send_message(
    message: schemas.ChatMessageCreate,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    """
    Send a new message to a chat or create a new chat if it doesn't exist.
    """
    chat_id = message.chat_id
    
    # If no chatId, try to find existing private chat or create new one
    if not chat_id and message.receiver_id:
        # Check for existing private chat between these two users
        subquery = select(models.ChatParticipant.chat_id).join(models.Chat).where(
            models.Chat.type == "private",
            models.ChatParticipant.user_id.in_([current_user.id, message.receiver_id])
        ).group_by(models.ChatParticipant.chat_id).having(func.count(models.ChatParticipant.chat_id) == 2)
        
        result = await db.execute(subquery)
        existing_chat_id = result.scalars().first()
        
        if existing_chat_id:
            chat_id = existing_chat_id
        else:
            # Create new private chat
            new_chat = models.Chat(type="private", status="active")
            db.add(new_chat)
            await db.commit()
            await db.refresh(new_chat)
            chat_id = new_chat.id
            
            # Add participants
            p1 = models.ChatParticipant(chat_id=chat_id, user_id=current_user.id)
            p2 = models.ChatParticipant(chat_id=chat_id, user_id=message.receiver_id)
            db.add(p1)
            db.add(p2)
            await db.commit()
            
    elif not chat_id and message.trip_id:
        # Group chat for trip
        # Find public chat for this trip
        query = select(models.Chat).where(
            models.Chat.trip_id == message.trip_id,
            models.Chat.type == "public"
        )
        result = await db.execute(query)
        chat = result.scalars().first()
        
        if chat:
            chat_id = chat.id
        else:
            # Create new public chat
            new_chat = models.Chat(type="public", trip_id=message.trip_id, status="active")
            db.add(new_chat)
            await db.commit()
            await db.refresh(new_chat)
            chat_id = new_chat.id
            
            # Add creator as participant (optional, usually handled elsewhere but safe to add)
            # Check if already participant
            q_part = select(models.ChatParticipant).where(
                models.ChatParticipant.chat_id == chat_id,
                models.ChatParticipant.user_id == current_user.id
            )
            res_part = await db.execute(q_part)
            if not res_part.scalars().first():
                p1 = models.ChatParticipant(chat_id=chat_id, user_id=current_user.id)
                db.add(p1)
                await db.commit()
            
    if not chat_id:
        raise HTTPException(status_code=400, detail="Could not determine chat")

    # Create message
    db_message = models.ChatMessage(
        chat_id=chat_id,
        sender_id=current_user.id,
        text=message.text,
        type=message.type,
        trip_id=message.trip_id
    )
    db.add(db_message)
    await db.commit()
    await db.refresh(db_message)
    
    return db_message

@router.get("/api/messages/conversations", response_model=schemas.ChatConversationBuckets)
async def get_conversations(
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    """
    Get all conversations for the current user, bucketed by type.
    Optimized to avoid loading all messages.
    """
    # Get all chats where user is participant
    # We need to join with other tables to get necessary info
    query = select(models.Chat).join(models.ChatParticipant).where(
        models.ChatParticipant.user_id == current_user.id
    ).options(
        selectinload(models.Chat.participants).selectinload(models.ChatParticipant.user),
        selectinload(models.Chat.trip)
    )
    
    result = await db.execute(query)
    chats = result.scalars().all()
    
    buckets = {
        "requested": [],
        "private": [],
        "public": [],
        "archived": []
    }
    
    for chat in chats:
        # Determine source info
        source = None
        if chat.type == "private":
            other_participant = next((p for p in chat.participants if p.user_id != current_user.id), None)
            if other_participant and other_participant.user:
                source = {
                    "type": "private",
                    "chatId": chat.id,
                    "otherUserId": other_participant.user.id,
                    "name": other_participant.user.name,
                    "avatarUrl": other_participant.user.avatar_url,
                    "avatarThumbnailUrl": other_participant.user.avatar_thumbnail_url
                }
        elif chat.type == "public":
            source = {
                "type": "public",
                "chatId": chat.id,
                "tripId": chat.trip_id,
                "name": chat.trip.title if chat.trip else "Trip Chat",
                "photoUrl": chat.trip.main_photo_url if chat.trip else None
            }
            
        if not source:
            continue
            
        # Get last message efficiently
        last_msg_query = select(models.ChatMessage).where(
            models.ChatMessage.chat_id == chat.id
        ).order_by(models.ChatMessage.created_at.desc()).limit(1).options(
            selectinload(models.ChatMessage.sender)
        )
        last_msg_res = await db.execute(last_msg_query)
        last_message = last_msg_res.scalars().first()
        
        # Calculate unread count efficiently
        my_participant = next((p for p in chat.participants if p.user_id == current_user.id), None)
        last_read_at = my_participant.last_read_at if my_participant else None
        
        unread_count = 0
        if last_read_at:
            count_query = select(func.count(models.ChatMessage.id)).where(
                models.ChatMessage.chat_id == chat.id,
                models.ChatMessage.created_at > last_read_at,
                models.ChatMessage.sender_id != current_user.id
            )
        else:
            count_query = select(func.count(models.ChatMessage.id)).where(
                models.ChatMessage.chat_id == chat.id,
                models.ChatMessage.sender_id != current_user.id
            )
            
        count_res = await db.execute(count_query)
        unread_count = count_res.scalar() or 0
            
        conversation = {
            "chatId": chat.id,
            "type": chat.type,
            "status": chat.status,
            "source": source,
            "lastMessage": last_message,
            "unreadCount": unread_count
        }
        
        if chat.status == "archived":
            buckets["archived"].append(conversation)
        elif chat.status == "requested":
            buckets["requested"].append(conversation)
        elif chat.type == "private":
            buckets["private"].append(conversation)
        else:
            buckets["public"].append(conversation)
            
    return buckets

@router.get("/api/messages/{chat_id}", response_model=List[schemas.ChatMessage])
async def get_chat_messages(
    chat_id: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    """
    Get messages for a specific chat.
    """
    try:
        uuid_obj = uuid.UUID(chat_id)
    except ValueError:
        raise HTTPException(status_code=404, detail="Chat not found")
        
    # Check participation
    query = select(models.ChatParticipant).where(
        models.ChatParticipant.chat_id == uuid_obj,
        models.ChatParticipant.user_id == current_user.id
    )
    result = await db.execute(query)
    if not result.scalars().first():
        raise HTTPException(status_code=403, detail="Not a participant")
        
    # Get messages
    query = select(models.ChatMessage).where(
        models.ChatMessage.chat_id == uuid_obj
    ).order_by(models.ChatMessage.created_at).options(
        selectinload(models.ChatMessage.sender)
    )
    result = await db.execute(query)
    messages = result.scalars().all()
    
    # Mark as read (update last_read_at)
    # We should update last_read_at to now
    query = select(models.ChatParticipant).where(
        models.ChatParticipant.chat_id == uuid_obj,
        models.ChatParticipant.user_id == current_user.id
    )
    result = await db.execute(query)
    participant = result.scalars().first()
    if participant:
        participant.last_read_at = func.now()
        await db.commit()
        
    return messages

@router.post("/api/messages/mark-read", status_code=status.HTTP_204_NO_CONTENT)
async def mark_messages_read(
    chatId: str,
    current_user: models.User = Depends(auth.get_current_user),
    db: AsyncSession = Depends(database.get_db)
):
    """
    Mark all messages in a chat as read.
    """
    try:
        uuid_obj = uuid.UUID(chatId)
    except ValueError:
        raise HTTPException(status_code=404, detail="Chat not found")
        
    query = select(models.ChatParticipant).where(
        models.ChatParticipant.chat_id == uuid_obj,
        models.ChatParticipant.user_id == current_user.id
    )
    result = await db.execute(query)
    participant = result.scalars().first()
    
    if participant:
        participant.last_read_at = func.now()
        await db.commit()
        
    return None
