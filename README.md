## Project Overview

Telegram workout assistant bot that generates workout plans and manages user locations/equipment.  
Users can interact via text or voice messages; voice is transcribed to text and then processed by the agent.

## Technology Stack

- **Language**: Python 3.12
- **Bot framework**: `aiogram`
- **LLM / orchestration**: `langchain-core`, `langchain-google-genai`, `langgraph`
- **Database**: PostgreSQL, `SQLAlchemy`
- **Config and models**: `pydantic`, `pydantic-settings`
- **Audio processing**: `faster-whisper`, `ffmpeg-python`, `ffmpeg`
- **Dependency management**: `uv`
- **Web server**: `aiohttp`
- **Containerization**: Docker, Docker Compose

## Getting Started

### 1. Clone the repository

```bash
git clone https://github.com/ALeliuhin/agentic_workout_planner.git
cd agentic_workout_planner
```

### 2. Configure environment

Create a `.env` file in the project root with the required variables (Telegram bot token, webhook, database, Gemini API key, etc.).  
For detailed variable list and examples, see `SETUP.md`.

### 3. Run with Docker Compose

```bash
docker-compose up -d --build
```

This starts PostgreSQL and the bot application and configures the webhook.

### 4. Stop the services

```bash
docker-compose down
```

For more detailed setup, troubleshooting, and ngrok configuration, refer to `SETUP.md`.

