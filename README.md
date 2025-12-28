# Synapse Backend

This is the backend for the Synapse application, built with Django and Neo4j. It provides an API for document processing, knowledge graph generation, and querying via LLMs.

## Prerequisites

- **Python 3.10+**
- **Neo4j Database** (Running locally or hosted)
- **Groq API Key** (For LLM inference)

## Setup Instructions

### 1. Clone the Repository

```bash
git clone <repository-url>
cd Backend
```

### 2. Create Virtual Environment

```bash
python -m venv venv
# Activate on macOS/Linux
source venv/bin/activate
# Activate on Windows
# venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a `.env` file in the `Backend` directory. You can use the example below:

```ini
# Security
SECRET_KEY=your-secure-secret-key-here
DEBUG=True

# Groq Configuration
GROQ_API_KEY=your_groq_api_key

# Neo4j Configuration
NEO4J_URI=neo4j://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_neo4j_password
NEO4J_DB=neo4j

# Hugging Face (Optional, for embeddings if used)
HF_TOKEN=your_huggingface_token
```

### 5. Run Migrations

Initialize the database schema:

```bash
python manage.py migrate
```

### 6. Start the Server

```bash
python manage.py runserver
```

The API will be available at `http://localhost:8000`.

## Directory Structure

- `synapse_backend/`: Core Django project settings and configuration.
- `chat/`: Main application logic for chat and file processing.
- `Agents/`: Custom agent logic for graph interactions.
- `uploads/`: Directory for temporary file storage (configured in settings).

## Key Features

- **Document Ingestion**: Upload PDF/text files to generate knowledge graphs.
- **GraphRAG**: Retrieval-Augmented Generation using Neo4j graph data.
- **Interactive Chat**: Chat interface powered by Groq and Neo4j.
