# Medical Scan API

A FastAPI-based API for medical scan processing and analysis with OCR capabilities, image processing, and DICOM support.

## Prerequisites

### Install Tesseract OCR
- **Ubuntu/Debian**: `sudo apt-get install tesseract-ocr`
- **macOS**: `brew install tesseract`
- **Windows**: Download installer from [GitHub](https://github.com/UB-Mannheim/tesseract/wiki)

### Install additional language packs (optional)
- **Ubuntu/Debian**: `sudo apt-get install tesseract-ocr-[lang]`
- **macOS**: `brew install tesseract-lang`

## Installation with uv

### Install uv (if not already installed)
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Or on macOS/Linux with Homebrew:
```bash
brew install uv
```

Or on Windows:
```bash
powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
```

### Setup Project

1. Create a virtual environment and install dependencies:
```bash
# Create virtual environment
uv venv

# Activate virtual environment
# On macOS/Linux:
source .venv/bin/activate
# On Windows:
.venv\Scripts\activate

# Install all dependencies from pyproject.toml
uv pip install -e .

# Or install with development dependencies
uv pip install -e ".[dev]"
```

2. Alternative: Use uv to run commands without activating venv:
```bash
# Install dependencies
uv pip install -e .

# Run the application directly with uv
uv run uvicorn app.main:app --reload
```

3. Create a `.env` file based on `.env.example` and add your Supabase credentials:
```
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_KEY=your-anon-key-here
SECRET_KEY=your-secret-key-here
```

4. Run the application:
```bash
# With activated virtual environment
uvicorn app.main:app --reload

# Or using uv directly
uv run uvicorn app.main:app --reload
```

## Development Commands

```bash
# Run tests
uv run pytest

# Format code
uv run black .

# Lint code
uv run ruff check .

# Type checking
uv run mypy .

# Run with hot reload
uv run uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## API Endpoints

### General
- `GET /` - Root endpoint
- `GET /test-db` - Test Supabase connection

### OCR Endpoints
- `POST /ocr/extract-text` - Extract text from uploaded image
  - Parameters:
    - `file`: Image file (required)
    - `language`: OCR language (default: 'eng')
    - `preprocess`: Apply preprocessing (default: true)
- `GET /ocr/languages` - Get available OCR languages

## Example Usage

### Extract text from image:
```bash
curl -X POST "http://localhost:8000/ocr/extract-text" \
  -F "file=@image.png" \
  -F "language=eng" \
  -F "preprocess=true"
```

## Project Structure
```
fastapi-project/
├── app/
│   ├── core/
│   │   ├── config.py      # Configuration settings
│   │   ├── database.py    # Supabase client
│   │   └── ocr.py         # OCR service
│   └── main.py           # FastAPI application
├── requirements.txt
├── .env.example
└── README.md
```

## Supabase Tables (Optional)

To store OCR results, create a table in Supabase:
```sql
CREATE TABLE ocr_results (
  id SERIAL PRIMARY KEY,
  filename TEXT,
  text TEXT,
  word_count INTEGER,
  language VARCHAR(10),
  created_at TIMESTAMP DEFAULT NOW()
);
```

## Deployment on Render

This project includes configuration for deploying on Render with Tesseract OCR support.

### Automatic Deployment
1. Connect your GitHub repository to Render
2. Render will automatically detect the `render.yaml` configuration
3. The Dockerfile will handle Tesseract installation during the build process

### Manual Deployment
1. Create a new Web Service on Render
2. Choose "Docker" as the runtime
3. Set the following environment variables:
   - `SUPABASE_URL`
   - `SUPABASE_KEY`
   - `SECRET_KEY`
   - Any other required environment variables

The Dockerfile automatically installs Tesseract OCR and all required system dependencies during the build process.