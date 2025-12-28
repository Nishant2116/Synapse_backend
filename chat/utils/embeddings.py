# embeddings.py
from sentence_transformers import SentenceTransformer
import numpy as np
from django.conf import settings

PREFERRED_MODEL = "google/embeddinggemma-300m"
FALLBACK_MODEL = "sentence-transformers/all-MiniLM-L6-v2"

def load_model():
    """
    Try to load the gated HF model with token; if it fails, fallback to a public model.
    """
    try:
        if settings.HF_TOKEN:
            # Attempt gated model with token
            m = SentenceTransformer(PREFERRED_MODEL, use_auth_token=settings.HF_TOKEN)
        else:
            # try gated model without token — will likely fail, but catch below
            m = SentenceTransformer(PREFERRED_MODEL)
        print(f"[+] Loaded preferred model: {PREFERRED_MODEL}")
        return m
    except Exception as e:
        print(f"[!] Could not load preferred model {PREFERRED_MODEL}: {e}")
        print(f"[*] Falling back to {FALLBACK_MODEL}")
        return SentenceTransformer(FALLBACK_MODEL)

def embed_texts(model: SentenceTransformer, texts, batch_size: int = 16):
    # returns numpy array (n, d)
    embs = model.encode(texts, convert_to_numpy=True, show_progress_bar=False, batch_size=batch_size)
    return embs

def embed_query(model: SentenceTransformer, query: str):
    return model.encode(query, convert_to_numpy=True)
