from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.database import supabase
from app.api.endpoints import chat

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=settings.DESCRIPTION,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(chat.router, prefix="/api/v1")

@app.get("/")
async def root():
    return {"message": "Medical Scan API with Perplexity Integration", "status": "connected"}

@app.get("/test-db")
async def test_database():
    try:
        # Example: Get data from a table named 'items' (you'll need to create this table in Supabase)
        response = supabase.table('items').select("*").execute()
        return {"status": "success", "data": response.data}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# OCR endpoints removed - now using Perplexity API for image analysis