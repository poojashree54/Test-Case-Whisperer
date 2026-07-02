# 🧪 Test Case Whisperer

An AI-powered FastAPI service that generates comprehensive test cases and analyzes code coverage using **Google Gemini**.

---

## ✨ Features

- **Generate test cases** for any code snippet in any language
- **Analyze coverage gaps** to identify untested branches and risky code
- Framework-aware: specify `pytest`, `jest`, `junit`, and more
- Clean REST API with auto-generated Swagger docs

---

## 🚀 Quick Start

### 1. Clone & navigate
```bash
cd test-case-whisperer
```

### 2. Create and activate a virtual environment
```bash
# Windows
python -m venv venv
venv\Scripts\activate

# macOS / Linux
python -m venv venv
source venv/bin/activate
```

### 3. Install dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure environment
```bash
cp .env.example .env
# Edit .env and add your GEMINI_API_KEY
```

### 5. Run the server
```bash
uvicorn app.main:app --reload
```

The API will be available at `http://localhost:8000`.
Interactive docs are at `http://localhost:8000/docs`.

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Health check |
| `POST` | `/generate-tests` | Generate test cases for code |
| `POST` | `/analyze-coverage` | Analyze test coverage gaps |

### Example Request — Generate Tests

```bash
curl -X POST http://localhost:8000/generate-tests \
  -H "Content-Type: application/json" \
  -d '{
    "code": "def add(a, b):\n    return a + b",
    "language": "python",
    "framework": "pytest"
  }'
```

### Example Request — Analyze Coverage

```bash
curl -X POST http://localhost:8000/analyze-coverage \
  -H "Content-Type: application/json" \
  -d '{
    "code": "def divide(a, b):\n    return a / b",
    "language": "python"
  }'
```

---

## 🗂️ Project Structure

```
test-case-whisperer/
├── app/
│   ├── __init__.py       # Package init
│   ├── main.py           # FastAPI app & route definitions
│   ├── agent.py          # Core Gemini agent logic
│   └── prompts.py        # System prompt constants
├── .env.example          # Environment variable template
├── requirements.txt      # Python dependencies
└── README.md             # This file
```

---

## 🔑 Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GEMINI_API_KEY` | ✅ Yes | Your Google Gemini API key |
| `GEMINI_MODEL` | ❌ No | Model override (default: `gemini-1.5-flash`) |

Get your free API key at [Google AI Studio](https://aistudio.google.com/app/apikey).

---

## 📄 License

MIT
