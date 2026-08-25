# n8n Automation Workflows

This directory holds the self-hosted n8n workflows configurations for the AI Knowledge Assistant automation layers.

---

## 1. Workflows Included

### Document Ingestion Monitor
- **Path**: `n8n/workflows/document_processing.json`
- **Purpose**: Listens to status notification webhooks dispatched by the FastAPI backend on document upload ingestion flows, validating states and sanitizing failures.
- **Workflow Pipeline**:
  ```
  [FastAPI Webhook] ──> [Check Status] ──┬──> [Set Success Data] ──> [Success Logging]
                                         └──> [Set Failure Data] ──> [Failure Logging]
  ```

---

## 2. Local Configuration & Run

### A. Start n8n using Docker Compose
n8n is fully integrated into the root `docker-compose.yml` file. You can start all services, including n8n, by running:
```bash
docker compose up -d
```
n8n will be available on `http://localhost:5678`.

### B. Manually run via single Docker container
If you want to run n8n on its own:
```bash
docker run -it --rm --name n8n -p 5678:5678 -v n8n_data:/home/node/.n8n n8nio/n8n:latest
```

---

## 3. Importing the Workflow into n8n

1. Open your browser and navigate to `http://localhost:5678`.
2. Follow the initial n8n admin account setup instructions (free and local).
3. Click on **Workflows** in the left sidebar and select **Add Workflow** (or select a blank template).
4. Click on the three dots `...` in the top right of the canvas, select **Import from File**, and load `n8n/workflows/document_processing.json`.
5. Click **Save** in the top right.
6. Toggle the workflow status in the top right to **Active** to begin listening to live webhooks.
