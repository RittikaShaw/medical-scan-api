from fastapi import APIRouter, HTTPException, UploadFile, File, Depends
from typing import Optional, List
from uuid import UUID
from datetime import datetime
from pydantic import BaseModel
from app.core.database import supabase
from app.core.config import settings
import io
import aiohttp
import json

router = APIRouter(prefix="/chat", tags=["chat"])

# Pydantic models
class ChatSessionResponse(BaseModel):
    id: UUID
    session_name: str
    is_active: bool
    created_at: datetime
    message_count: int = 0

class ChatMessageResponse(BaseModel):
    id: UUID
    session_id: UUID
    sender_type: str
    message_type: str
    content: str
    metadata: Optional[dict] = None
    created_at: datetime

class SendMessageRequest(BaseModel):
    session_id: UUID
    content: str
    image_url: Optional[str] = None

class ChatSessionCreate(BaseModel):
    session_name: Optional[str] = None

# Updated models to include user_id
class ChatSessionCreateRequest(BaseModel):
    user_id: str
    session_name: Optional[str] = None

class UploadImageRequest(BaseModel):
    file_url: str
    file_name: str
    mime_type: str = "image/jpeg"
    message: Optional[str] = "Please help me with reading the image"

@router.post("/sessions", response_model=ChatSessionResponse)
async def create_chat_session(
    session_data: ChatSessionCreateRequest
):
    """Create a new chat session"""
    try:
        # Call the stored function to create session
        result = supabase.rpc(
            'create_chat_session',
            {
                'p_user_id': session_data.user_id,
                'p_session_name': session_data.session_name
            }
        ).execute()
        
        # Get the created session details
        session = supabase.table('chat_sessions').select('*').eq('id', result.data).single().execute()
        
        return ChatSessionResponse(**session.data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/sessions/{user_id}", response_model=List[ChatSessionResponse])
async def get_chat_sessions(
    user_id: str,
    is_active: Optional[bool] = None
):
    """Get all chat sessions for a specific user with message count"""
    try:
        query = supabase.table('chat_sessions').select('*, chat_messages(count)').eq('user_id', user_id)
        
        if is_active is not None:
            query = query.eq('is_active', is_active)
        
        result = query.order('created_at', desc=True).execute()
        
        # Process the results to include message count
        sessions = []
        for session in result.data:
            session_data = {
                'id': session['id'],
                'session_name': session['session_name'],
                'is_active': session['is_active'],
                'created_at': session['created_at'],
                'message_count': session['chat_messages'][0]['count'] if session.get('chat_messages') else 0
            }
            sessions.append(ChatSessionResponse(**session_data))
        
        return sessions
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/sessions/{session_id}/messages")
async def get_chat_messages(
    session_id: UUID,
    limit: int = 50,
    offset: int = 0
):
    """Get messages for a specific chat session with image details"""
    try:
        # Get messages with left join to uploaded_images for image messages
        messages = supabase.table('chat_messages')\
            .select('*, uploaded_images!left(id, file_name, file_url, file_size, mime_type, width, height)')\
            .eq('session_id', str(session_id))\
            .order('created_at')\
            .range(offset, offset + limit - 1)\
            .execute()
        
        # Process messages to include image data in metadata for image messages
        processed_messages = []
        for msg in messages.data:
            # Ensure msg is not None
            if not msg:
                continue
                
            # Safely get metadata, ensuring it's a dict
            metadata = msg.get('metadata')
            if metadata is None:
                metadata = {}
            elif not isinstance(metadata, dict):
                metadata = {}
            
            message_data = {
                'id': msg['id'],
                'session_id': msg['session_id'],
                'sender_type': msg['sender_type'],
                'message_type': msg['message_type'],
                'content': msg['content'],
                'created_at': msg['created_at'],
                'metadata': metadata
            }
            
            # If it's an image message and we have image data, include it in metadata
            if msg.get('message_type') == 'image' and msg.get('uploaded_images'):
                # Get the first image (there should only be one per message)
                image_data = msg['uploaded_images'][0] if msg['uploaded_images'] else None
                if image_data:
                    # Ensure metadata is a dict before spreading
                    current_metadata = message_data.get('metadata')
                    if not isinstance(current_metadata, dict):
                        current_metadata = {}
                    
                    message_data['metadata'] = {
                        **current_metadata,
                        'image': {
                            'id': image_data.get('id'),
                            'file_name': image_data.get('file_name'),
                            'file_url': image_data.get('file_url'),
                            'file_size': image_data.get('file_size'),
                            'mime_type': image_data.get('mime_type'),
                            'width': image_data.get('width'),
                            'height': image_data.get('height')
                        }
                    }
            
            processed_messages.append(message_data)
        
        return processed_messages
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/sessions/{session_id}/messages", response_model=ChatMessageResponse)
async def send_text_message(
    session_id: UUID,
    message: SendMessageRequest
):
    """Send a text message in a chat session"""
    try:
        # Determine message type based on image_url presence
        message_type = 'image' if message.image_url else 'text'
        
        # Create metadata if image_url is provided
        metadata = None
        if message.image_url:
            metadata = {
                'image': {
                    'file_url': message.image_url
                }
            }
        
        # Create user message
        user_message = supabase.table('chat_messages').insert({
            'session_id': str(session_id),
            'sender_type': 'user',
            'message_type': message_type,
            'content': message.content,
            'metadata': metadata
        }).execute()
        
        # Get recent messages for context (excluding the message we just created)
        recent_messages = await get_chat_messages(session_id, limit=10)
        # Remove the last message (which is the one we just created)
        if recent_messages and recent_messages[-1]['id'] == user_message.data[0]['id']:
            recent_messages = recent_messages[:-1]
        
        # Call Perplexity API with image URL if provided
        if message.image_url:
            perplexity_response = await call_perplexity_api_with_image(message.content, message.image_url, recent_messages)
        else:
            perplexity_response = await call_perplexity_api(message.content, recent_messages)
        
        # Create bot message
        bot_message = supabase.table('chat_messages').insert({
            'session_id': str(session_id),
            'sender_type': 'bot',
            'message_type': 'text',
            'content': perplexity_response
        }).execute()
        
        return ChatMessageResponse(**user_message.data[0])
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/sessions/{session_id}/upload-image")
async def upload_image(
    session_id: UUID,
    image_data: UploadImageRequest
):
    """Upload an image and perform OCR"""
    try:
        # Validate file type
        if not image_data.mime_type.startswith('image/'):
            raise HTTPException(status_code=400, detail="File must be an image")
        
        # Download image from URL
        async with aiohttp.ClientSession() as session:
            async with session.get(image_data.file_url) as response:
                if response.status != 200:
                    raise HTTPException(status_code=400, detail="Failed to download image from URL")
                contents = await response.read()
                file_size = len(contents)
        
        # Use the provided URL directly
        file_url = image_data.file_url
        
        # Process image upload (call stored function)
        image_result = supabase.rpc(
            'process_image_upload',
            {
                'p_session_id': str(session_id),
                'p_file_name': image_data.file_name,
                'p_file_url': file_url,
                'p_file_size': file_size,
                'p_mime_type': image_data.mime_type
            }
        ).execute()
        
        image_id = image_result.data
        
        # Call Perplexity API to analyze the image
        perplexity_response = await call_perplexity_api_for_image(file_url, image_data.message)
        
        # Create bot message with Perplexity response
        supabase.table('chat_messages').insert({
            'session_id': str(session_id),
            'sender_type': 'bot',
            'message_type': 'text',
            'content': perplexity_response
        }).execute()
        
        return {
            "status": "success",
            "image_id": image_id,
            "perplexity_response": perplexity_response
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/sessions/{session_id}/state")
async def get_chat_state(
    session_id: UUID
):
    """Get current state of the chat session"""
    try:
        
        # Get current state
        state = supabase.table('chat_states').select('*').eq('session_id', str(session_id)).single().execute()
        
        return {
            "session_id": session_id,
            "current_state": state.data["current_state"],
            "context": state.data.get("context", {})
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

async def call_perplexity_api_with_image(user_message: str, image_url: str, recent_messages: List[dict]) -> str:
    """Call Perplexity API with both text and image"""
    try:
        # Build messages array for Perplexity
        messages = [
            {
                "role": "system",
                "content": "You are an expert assistant. Always greet the user politely at the beginning of the conversation by saying, Hi, how are you? How can I help you? Respond to all other queries with concise bullet points and brief answer."
            }
        ]
        
        # Add recent messages as context
        # Ensure messages alternate between user and assistant
        last_role = "system"
        for msg in recent_messages:
            if msg.get('sender_type') == 'user' and last_role != 'user':
                if msg.get('message_type') == 'text':
                    messages.append({"role": "user", "content": msg.get('content', '')})
                    last_role = "user"
                elif msg.get('message_type') == 'image' and msg.get('metadata', {}).get('image', {}).get('file_url'):
                    # Only send image_url for image messages
                    messages.append({
                        "role": "user", 
                        "content": [{
                            "type": "image_url",
                            "image_url": {
                                "url": msg['metadata']['image']['file_url']
                            }
                        }]
                    })
                    last_role = "user"
            elif msg.get('sender_type') == 'bot' and last_role == 'user':
                messages.append({"role": "assistant", "content": msg.get('content', '')})
                last_role = "assistant"
        
        # Add current message with both text and image
        messages.append({
            "role": "user",
            "content": [
                {"type": "text", "text": user_message},
                {
                    "type": "image_url",
                    "image_url": {
                        "url": image_url
                    }
                }
            ]
        })
        
        # Prepare request body
        request_body = {
            "model": "sonar-pro",
            "messages": messages
        }
        
        # Debug: Print messages to see what we're sending
        print("Messages being sent to Perplexity:")
        for i, msg in enumerate(messages):
            print(f"{i}: Role: {msg['role']}, Content: {msg.get('content', 'N/A')[:100] if isinstance(msg.get('content'), str) else 'Complex content'}")
        
        # Call Perplexity API
        async with aiohttp.ClientSession() as session:
            headers = {
                "Authorization": f"Bearer {settings.PERPLEXITY_API_KEY}",
                "Content-Type": "application/json"
            }
            
            async with session.post(
                "https://api.perplexity.ai/chat/completions",
                headers=headers,
                json=request_body
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    print(f"Perplexity API error: {error_text}")
                    return "I'm sorry, I encountered an error while processing your request. Please try again."
                
                result = await response.json()
                # Extract content from choices array
                if 'choices' in result and len(result['choices']) > 0:
                    return result['choices'][0]['message']['content']
                else:
                    return "I'm sorry, I couldn't generate a response. Please try again."
                
    except Exception as e:
        print(f"Error calling Perplexity API: {str(e)}")
        return "I'm sorry, I encountered an error while processing your request. Please try again."

async def call_perplexity_api_for_image(image_url: str, user_message: str = "Please help me with reading the image") -> str:
    """Call Perplexity API specifically for image analysis"""
    try:
        messages = [
            {
                "role": "system",
                "content": "You are an expert assistant. Always greet the user politely at the beginning of the conversation by saying, Hi, how are you? How can I help you? Respond to all other queries with concise bullet points and brief answer."
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": image_url
                        }
                    }
                ]
            }
        ]
        
        # Prepare request body
        request_body = {
            "model": "sonar-pro",
            "messages": messages
        }
        
        # Debug: Print messages to see what we're sending
        print("Messages being sent to Perplexity:")
        for i, msg in enumerate(messages):
            print(f"{i}: Role: {msg['role']}, Content: {msg.get('content', 'N/A')[:100] if isinstance(msg.get('content'), str) else 'Complex content'}")
        
        # Call Perplexity API
        async with aiohttp.ClientSession() as session:
            headers = {
                "Authorization": f"Bearer {settings.PERPLEXITY_API_KEY}",
                "Content-Type": "application/json"
            }
            
            async with session.post(
                "https://api.perplexity.ai/chat/completions",
                headers=headers,
                json=request_body
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    print(f"Perplexity API error: {error_text}")
                    return "I'm sorry, I encountered an error while analyzing your image. Please try again."
                
                result = await response.json()
                # Extract content from choices array
                if 'choices' in result and len(result['choices']) > 0:
                    return result['choices'][0]['message']['content']
                else:
                    return "I'm sorry, I couldn't generate a response. Please try again."
                
    except Exception as e:
        print(f"Error calling Perplexity API: {str(e)}")
        return "I'm sorry, I encountered an error while analyzing your image. Please try again."

async def call_perplexity_api(user_message: str, recent_messages: List[dict]) -> str:
    """Call Perplexity API with the user message and context"""
    try:
        # Build messages array for Perplexity
        messages = [
            {
                "role": "system",
                "content": "You are an expert assistant. Always greet the user politely at the beginning of the conversation by saying, Hi, how are you? How can I help you? Respond to all other queries with concise bullet points and brief answer."
            }
        ]
        
        # Add recent messages as context
        # Ensure messages alternate between user and assistant
        last_role = "system"
        for msg in recent_messages:
            if msg.get('sender_type') == 'user' and last_role != 'user':
                if msg.get('message_type') == 'text':
                    messages.append({"role": "user", "content": msg.get('content', '')})
                    last_role = "user"
                elif msg.get('message_type') == 'image' and msg.get('metadata', {}).get('image', {}).get('file_url'):
                    # Only send image_url for image messages
                    messages.append({
                        "role": "user", 
                        "content": [{
                            "type": "image_url",
                            "image_url": {
                                "url": msg['metadata']['image']['file_url']
                            }
                        }]
                    })
                    last_role = "user"
            elif msg.get('sender_type') == 'bot' and last_role == 'user':
                messages.append({"role": "assistant", "content": msg.get('content', '')})
                last_role = "assistant"
        
        # Add current user message
        # Check if the current message is about an image by looking at the most recent image in the conversation
        last_image_url = None
        for msg in reversed(recent_messages):
            if msg.get('message_type') == 'image' and msg.get('metadata', {}).get('image', {}).get('file_url'):
                last_image_url = msg['metadata']['image']['file_url']
                break
        
        # If discussing an image, include both text and image
        if last_image_url and any(word in user_message.lower() for word in ['image', 'picture', 'photo', 'scan', 'prescription', 'document']):
            messages.append({
                "role": "user",
                "content": [
                    {"type": "text", "text": user_message},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": last_image_url
                        }
                    }
                ]
            })
        else:
            messages.append({
                "role": "user",
                "content": [{"type": "text", "text": user_message}]
            })
        
        # Prepare request body
        request_body = {
            "model": "sonar-pro",
            "messages": messages
        }
        
        # Debug: Print messages to see what we're sending
        print("Messages being sent to Perplexity:")
        for i, msg in enumerate(messages):
            print(f"{i}: Role: {msg['role']}, Content: {msg.get('content', 'N/A')[:100] if isinstance(msg.get('content'), str) else 'Complex content'}")
        
        # Call Perplexity API
        async with aiohttp.ClientSession() as session:
            headers = {
                "Authorization": f"Bearer {settings.PERPLEXITY_API_KEY}",
                "Content-Type": "application/json"
            }
            
            async with session.post(
                "https://api.perplexity.ai/chat/completions",
                headers=headers,
                json=request_body
            ) as response:
                if response.status != 200:
                    error_text = await response.text()
                    print(f"Perplexity API error: {error_text}")
                    return "I'm sorry, I encountered an error while processing your request. Please try again."
                
                result = await response.json()
                # Extract content from choices array
                if 'choices' in result and len(result['choices']) > 0:
                    return result['choices'][0]['message']['content']
                else:
                    return "I'm sorry, I couldn't generate a response. Please try again."
                
    except Exception as e:
        print(f"Error calling Perplexity API: {str(e)}")
        return "I'm sorry, I encountered an error while processing your request. Please try again."

def generate_bot_response(user_message: str, session_id: str) -> str:
    """Generate appropriate bot response based on user message and session state"""
    # Get current state
    state_result = supabase.table('chat_states').select('*').eq('session_id', session_id).single().execute()
    current_state = state_result.data["current_state"] if state_result.data else "greeting"
    
    # Simple response logic
    user_message_lower = user_message.lower()
    
    if any(greeting in user_message_lower for greeting in ["hello", "hi", "hey", "good morning", "good afternoon"]):
        # Update state to awaiting_image
        supabase.table('chat_states').update({
            'current_state': 'awaiting_image'
        }).eq('session_id', session_id).execute()
        
        return "Hello! I'm here to help you extract text from images. Please upload an image and I'll read the text for you."
    
    elif any(word in user_message_lower for word in ["upload", "image", "picture", "photo"]):
        return "Sure! Please click the upload button to select an image from your device."
    
    elif any(word in user_message_lower for word in ["thank", "thanks", "bye", "goodbye"]):
        return "You're welcome! Feel free to upload more images anytime. Have a great day!"
    
    elif current_state == 'awaiting_image':
        return "I'm ready to process your image. Please upload an image file and I'll extract the text for you."
    
    else:
        return "I can help you extract text from images. Would you like to upload an image?"