# AI-Powered Knowledge Assistant (RAG)

An internship-quality **AI-Powered Knowledge Assistant** using **Retrieval-Augmented Generation (RAG)**. Users upload documents (PDF, DOCX, TXT) and ask natural language questions to receive grounded answers backed strictly by citations from the uploaded knowledge base.

---

## 1. Why this Technology Stack?

### Why FAISS?
FAISS (Facebook AI Similarity Search) is a library for efficient similarity search of dense vectors. Since this is a simple, cost-sensitive internship demo, using FAISS locally removes the dependency on paid external cloud vector databases (such as Pinecone). It compiles flat indices quickly and is highly responsive in resource-restricted envs.

### Why Sentence Transformers?
Local embedding generation using Sentence Transformers (`all-MiniLM-L6-v2`) eliminates the need for paid API keys (like OpenAI Embeddings). It runs entirely local to the Python CPU container, making it completely free, private, and independent.

### Why Gemini?
The Google Gemini API (specifically `gemini-3.6-flash`) offers a generous free tier, high processing speeds, and advanced context window capabilities, making it the perfect fit for developers deploying lightweight, free-tier prototypes.

### Why MongoDB?
MongoDB stores JSON-like document structures naturally. Storing structured text chunks and document metadata fields (filename, upload date, status logs) in MongoDB Atlas Free Tier is seamless and requires zero paid clusters.

### Why n8n?
n8n is an open-source workflow automation node engine. Self-hosting n8n locally or inside Docker allows orchestrating background alerts and log processing pipelines for free, without subscribing to cloud automation plans (such as Zapier).

### Why Vercel + Render?
Vercel is the gold standard for deploying React/Next.js frontends due to its global CDN edge speeds and simple CI/CD integrations. Render provides a free-tier Docker/Python hosting environment suitable for running our FastAPI server without cost.

---

## 2. Architecture & RAG Pipeline

```
  [User Client] ────> [FastAPI Server] ────> [Sentence Transformers]
                             │                       │
                             ▼                       ▼
                     [(MongoDB Atlas)]         [FAISS (disk)]
                             │                       │
                             ▼                       ▼
                     [Metadata/Chunks]       [Vector Similarity]
                             │
                             ▼
                     [Grounded Prompt] ────> [Google Gemini API]
```

### Ingestion Flow
1. **Upload**: User posts a document to `/api/v1/documents/upload`.
2. **Parsing**: Extracted text (via PyMuPDF for PDF, python-docx for DOCX, utf-8 for TXT) is cleaned and divided into overlapping chunks.
3. **Embeddings**: A singleton Sentence Transformer model vectorizes chunks.
4. **FAISS & MongoDB**: Embeddings are written to the local FAISS index file. Metadata and raw texts are saved to MongoDB.
5. **n8n Alerts**: An outgoing webhook dispatches success or failure status packets to the n8n webhook listener.

### Query Flow
1. **Query**: User posts a question.
2. **Lookup**: Query text is vectorized and FAISS retrieves chunks passing a `RELEVANCE_THRESHOLD` of `0.35` (up to `TOP_K=4`).
3. **Refusal/Grounding**: If no chunks pass the threshold, the backend returns a direct refusal. Otherwise, matching text is sandboxed between `[START OF UNTRUSTED DATA]` and `[END OF UNTRUSTED DATA]` system prompt delimiters.
4. **LLM Response**: Gemini synthesizes a grounded answer, which the API returns along with filename and page-number citations.

---

## 3. Environment Variables

Create a `.env` file in the root based on `.env.example`:

| Variable | Description | Example |
| :--- | :--- | :--- |
| `ENVIRONMENT` | Run environment | `development` / `production` |
| `GEMINI_API_KEY` | Google Generative AI API Key | `AIzaSy...` |
| `GEMINI_MODEL` | Target Gemini Model | `gemini-3.6-flash` |
| `MONGODB_URI` | Database connection URI | `mongodb://localhost:27017/rag_database` |
| `MAX_UPLOAD_SIZE` | Hard cap file size upload (bytes) | `10485760` (10MB) |
| `BACKEND_CORS_ORIGINS` | Permitted CORS URLs | `http://localhost:3000` |
| `N8N_WEBHOOK_URL` | Destination webhook alert listener | `http://localhost:5678/webhook-test/...` |

---

## 4. Local Setup Guide

### System Requirements
- Python 3.10+
- Node.js 18+
- MongoDB local instance or MongoDB Atlas account

### A. Run Backend
1. Initialize a virtual environment:
   ```bash
   python -m venv venv
   .\venv\Scripts\activate       # Windows
   source venv/bin/activate     # macOS/Linux
   ```
2. Install Python dependencies:
   ```bash
   pip install -r backend/requirements.txt
   ```
3. Run FastAPI using Uvicorn:
   ```bash
   python -m backend.app.main
   ```
   Swagger docs: `http://localhost:8000/api/v1/docs`

### B. Run Frontend
1. Navigate to the frontend directory:
   ```bash
   cd frontend
   npm install
   ```
2. Launch the client dev server:
   ```bash
   npm run dev
   ```
   Dashboard: `http://localhost:3000`

---

## 5. Docker Setup

To run the entire suite locally (FastAPI, Next.js, MongoDB, n8n) in a unified network:
```bash
docker compose config
docker compose up -d --build
```
- Frontend: `http://localhost:3000`
- Backend: `http://localhost:8000`
- n8n: `http://localhost:5678`

---

## 6. n8n Setup & Import
1. Access local n8n on `http://localhost:5678`.
2. Navigate to **Workflows** -> **Import from File**.
3. Import `n8n/workflows/document_processing.json`.
4. Save and toggle the workflow state in the top right to **Active**.
5. Set `N8N_WEBHOOK_URL` in `.env` to point to the n8n Webhook address.

---

## 7. Cloud Deployment Guides

### A. Metadata Database (MongoDB Atlas)
1. Sign up for a free shared cluster on [MongoDB Atlas](https://www.mongodb.com/cloud/atlas).
2. Create a database user and configure IP access list (`0.0.0.0/0` for Render server endpoints).
3. Copy the cluster SRV connection string (e.g. `mongodb+srv://...`) and set it as `MONGODB_URI` in Render.

### B. Backend API (Render)
1. Sign up on [Render](https://render.com).
2. Create a new **Web Service** and link your Git repository.
3. Configure settings:
   - **Environment**: `Docker`
   - **Docker Context**: `backend` (if prompting for Dockerfile context directory)
   - **Plan**: `Free`
4. Set Environment Variables:
   - `GEMINI_API_KEY` (Gemini credentials)
   - `MONGODB_URI` (MongoDB Atlas SRV String)
   - `BACKEND_CORS_ORIGINS` (Deployed Vercel frontend URL)
5. Render automatically sets the dynamic `$PORT` environment variable, which our container binds to at startup.

### C. Frontend client (Vercel)
1. Sign up on [Vercel](https://vercel.com).
2. Select **Import Project** and link your Git repository.
3. Select `frontend` as the **Root Directory**.
4. Set Environment Variables:
   - `NEXT_PUBLIC_API_URL` (Deployed Render API URL, e.g. `https://my-backend.onrender.com`)
5. Click **Deploy**.

---

## 8. Free-Tier File Persistence Warning

> [!WARNING]
> **Render's Ephemeral Filesystem Limitation**: Because Render's Free Tier runs on ephemeral server containers, any local disk changes (including files in `uploads/` and FAISS index arrays in `data/faiss_index`) are deleted when the service sleeps due to inactivity or restarts.
>
> Although document metadata and raw text remain persistently saved in MongoDB Atlas, searches will return no vectors unless files are uploaded again. The client dashboard displays an alert banner explaining this behavior clearly.

---

## 9. Testing & QA

### Running Backend Tests
Execute pytest test suites covering RAG evaluation, webhook triggers, and FAISS idempotency:
```bash
$env:PYTHONPATH="."
.\venv\Scripts\pytest backend/tests
```

### Running Frontend Verification
Confirm build and lint quality:
```bash
cd frontend
npm run lint
npm run build
```
