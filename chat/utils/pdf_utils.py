# pdf_utils.py
from PyPDF2 import PdfReader
import uuid
import os
from typing import List, Dict
from django.conf import settings

def save_upload(uploaded_file) -> str:
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    filename = uploaded_file.name
    unique = f"{uuid.uuid4().hex[:8]}_{filename}"
    path = os.path.join(settings.UPLOAD_DIR, unique)
    with open(path, "wb") as f:
        f.write(uploaded_file.getbuffer())
    return path

def extract_text_from_pdf(path: str) -> str:
    reader = PdfReader(path)
    texts = []
    for page in reader.pages:
        try:
            t = page.extract_text() or ""
        except Exception:
            t = ""
        texts.append(t)
    return "\n\n".join(texts)

def chunk_text(text: str, chunk_size: int = settings.CHUNK_SIZE, overlap: int = settings.CHUNK_OVERLAP) -> List[Dict]:
    words = text.split()
    chunks = []
    i = 0
    idx = 0
    while i < len(words):
        chunk_words = words[i:i + chunk_size]
        chunk_text = " ".join(chunk_words).strip()
        if chunk_text:
            chunks.append({"id": f"p_{idx}_{uuid.uuid4().hex[:6]}", "text": chunk_text, "idx": idx})
            idx += 1
        if chunk_size - overlap > 0:
            i += chunk_size - overlap
        else:
            i += chunk_size
    return chunks
