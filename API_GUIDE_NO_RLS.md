# API Guide (RLS Disabled)

Since RLS is disabled, the API now accepts `user_id` as a request parameter.

## Endpoints

### 1. Create Chat Session

```bash
curl -X POST http://localhost:8000/api/v1/chat/sessions \
  -H "Content-Type: application/json" \
  -d '{
    "user_id": "fbcb6e28-4c3e-42ba-84db-ed4491085788",
    "session_name": "Test Session"
  }'
```

### 2. Get User's Sessions

```bash
curl -X GET http://localhost:8000/api/v1/chat/sessions/fbcb6e28-4c3e-42ba-84db-ed4491085788
```

### 3. Get Messages

```bash
curl -X GET http://localhost:8000/api/v1/chat/sessions/{session_id}/messages?limit=50&offset=0
```

**Response Format:**
```json
[
  {
    "id": "message-uuid",
    "session_id": "session-uuid",
    "sender_type": "user",
    "message_type": "text",
    "content": "Hello!",
    "created_at": "2024-01-09T10:00:00",
    "metadata": {}
  },
  {
    "id": "message-uuid-2",
    "session_id": "session-uuid",
    "sender_type": "bot",
    "message_type": "text",
    "content": "Hello! I can help you extract text from images.",
    "created_at": "2024-01-09T10:00:01",
    "metadata": {}
  },
  {
    "id": "message-uuid-3",
    "session_id": "session-uuid",
    "sender_type": "user",
    "message_type": "image",
    "content": "medical-report.jpg",
    "created_at": "2024-01-09T10:00:02",
    "metadata": {
      "image": {
        "id": "image-uuid",
        "file_name": "medical-report.jpg",
        "file_url": "https://example.com/medical-report.jpg",
        "file_size": 1024000,
        "mime_type": "image/jpeg",
        "width": 1920,
        "height": 1080
      }
    }
  }
]
```

**Query Parameters:**
- `limit` (optional): Number of messages to retrieve (default: 50)
- `offset` (optional): Number of messages to skip (default: 0)

### 4. Send Message

```bash
curl -X POST http://localhost:8000/api/v1/chat/sessions/{session_id}/messages \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "{session_id}",
    "content": "Hello!"
  }'
```

### 5. Upload Image

```bash
curl -X POST http://localhost:8000/api/v1/chat/sessions/{session_id}/upload-image \
  -H "Content-Type: application/json" \
  -d '{
    "file_url": "https://example.com/image.jpg",
    "file_name": "medical-report.jpg",
    "mime_type": "image/jpeg"
  }'
```

### 6. Get Chat State

```bash
curl -X GET http://localhost:8000/api/v1/chat/sessions/{session_id}/state
```

## JavaScript Example

```javascript
// Create session
const response = await fetch('http://localhost:8000/api/v1/chat/sessions', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({
    user_id: 'fbcb6e28-4c3e-42ba-84db-ed4491085788',
    session_name: 'Medical Report Analysis'
  })
});

const session = await response.json();
console.log('Session ID:', session.id);

// Upload image from URL
const uploadResponse = await fetch(`http://localhost:8000/api/v1/chat/sessions/${session.id}/upload-image`, {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json'
  },
  body: JSON.stringify({
    file_url: 'https://example.com/medical-scan.jpg',
    file_name: 'medical-scan.jpg',
    mime_type: 'image/jpeg'
  })
});

const uploadResult = await uploadResponse.json();
console.log('OCR Result:', uploadResult.extracted_text);
```

## Important Security Note

Since RLS is disabled, ensure:
1. Validate `user_id` in your application layer
2. Implement proper authentication before calling these APIs
3. Don't expose these endpoints directly to untrusted clients
4. Consider re-enabling RLS once authentication is properly implemented