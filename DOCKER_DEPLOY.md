# Running Hotel Receptionist in Docker (Any Device)

This setup packages the entire application (FastAPI backend, LangGraph agent, PMS frontend, and MySQL 8.0 database with schema & seed data) into two self-contained Docker images. You do **not** need to copy the project source code or install Python/MySQL on the target device.

---

## 1. Build the images (on this machine)

Make sure Docker Desktop is installed and running, then run from the project root:

```bash
docker compose build
```

You can test it locally first with:

```bash
docker compose up -d
```

Then open:
- **PMS Frontend**: `http://localhost:8000/pms/`
- **API Docs**: `http://localhost:8000/docs`
- **Health Check**: `http://localhost:8000/health`

---

## 2. Move to another device (choose Method A or Method B)

### Method A: Transfer a single archive file (no Docker account required)

1. Export both images into one `.tar` file:
   ```bash
   docker save -o hotel-receptionist-images.tar hotel-receptionist-app:latest hotel-receptionist-db:latest
   ```
2. Copy **only 3 files** to a folder on the other device:
   - `hotel-receptionist-images.tar`
   - `docker-compose.yml`
   - `.env` (copy from `.env.example` and fill in `DB_PASS`, `JWT_SECRET_KEY`, and your LLM API key)
3. On the other device (with Docker installed), run in that folder:
   ```bash
   docker load -i hotel-receptionist-images.tar
   docker compose up -d --no-build
   ```

### Method B: Push to Docker Hub or GitHub Container Registry (no large file transfer)

1. Tag and push both images (replace `<your-user>` with your Docker Hub username or `ghcr.io/<your-user>`):
   ```bash
   docker tag hotel-receptionist-app:latest <your-user>/hotel-receptionist-app:latest
   docker tag hotel-receptionist-db:latest <your-user>/hotel-receptionist-db:latest
   docker push <your-user>/hotel-receptionist-app:latest
   docker push <your-user>/hotel-receptionist-db:latest
   ```
2. On the other device, copy **only 2 files**:
   - `docker-compose.yml`
   - `.env` (add `IMAGE_PREFIX=<your-user>/` at the top)
3. Pull and start:
   ```bash
   docker compose pull
   docker compose up -d --no-build
   ```

---

## Useful Commands

| Action | Command |
| :--- | :--- |
| View live logs | `docker compose logs -f` |
| Stop containers (keep DB data) | `docker compose down` |
| Stop and wipe DB data (fresh reset) | `docker compose down -v` |
| Change exposed port | Set `APP_PORT=8080` in `.env` |

## Note on Local Ollama

If `MODEL_PROVIDER=ollama` is set in `.env` and Ollama is running on the host machine (outside Docker), set:

```env
OLLAMA_BASE_URL=http://host.docker.internal:11434
```
