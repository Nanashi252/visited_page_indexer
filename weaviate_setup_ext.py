# requirements: fastapi, uvicorn, weaviate-client, sentence-transformers, torch (CPU reicht)

import os, uuid
from fastapi import FastAPI, HTTPException, Query, Request
from dotenv import load_dotenv
from contextlib import asynccontextmanager
import weaviate
from weaviate.auth import AuthApiKey
from weaviate.classes.config import Property, DataType, Configure
from fastapi.middleware.cors import CORSMiddleware
from models import Article
from datetime import datetime
from sentence_transformers import SentenceTransformer
import numpy as np

load_dotenv()
WEAVIATE_URL = os.getenv("WEAVIATE_URL")
WEAVIATE_API_KEY = os.getenv("WEAVIATE_API_KEY")
COLLECTION_NAME = "WebArticle"

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)

client = None
emb_model = SentenceTransformer("intfloat/multilingual-e5-base") #Multilingual um Englisch und Deutsch zu mischen

@asynccontextmanager
async def lifespan(app: FastAPI):
    global client, emb_model
    print("🔌 Verbinde mit Weaviate...")
    client = weaviate.connect_to_weaviate_cloud(
        cluster_url=WEAVIATE_URL,
        auth_credentials=AuthApiKey(WEAVIATE_API_KEY)
    )
    print("🧠 Lade Embedding-Modell...")
    emb_model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

    try:
        cols = client.collections.list_all()
        if COLLECTION_NAME not in cols:
            # KEIN serverseitiger Vectorizer → wir schicken die Vektoren selbst mit
            client.collections.create(
                name=COLLECTION_NAME,
                properties=[
                    Property(name="title", data_type=DataType.TEXT),
                    Property(name="url", data_type=DataType.TEXT),
                    Property(name="hostname", data_type=DataType.TEXT),
                    Property(name="timestamp", data_type=DataType.DATE),
                    Property(name="description", data_type=DataType.TEXT),
                    Property(name="keywords", data_type=DataType.TEXT),
                    Property(name="lang", data_type=DataType.TEXT),
                    Property(name="h1", data_type=DataType.TEXT),
                    Property(name="h2", data_type=DataType.TEXT_ARRAY),
                    Property(name="text", data_type=DataType.TEXT),
                ],
                vectorizer_config=Configure.Vectorizer.none()
            )
            print("✅ Collection erstellt.")
        else:
            print("✅ Collection vorhanden.")
        yield
    finally:
        print("🔌 Verbindung zu Weaviate wird geschlossen...")
        client.close()

app.router.lifespan_context = lifespan

from weaviate.classes.config import Property, DataType  # ist bei dir schon importiert

@app.post("/admin/reset")
def admin_reset():
    """
    Löscht die Collection 'WebArticle' (falls vorhanden) und legt sie neu an.
    Wichtig: KEIN server-seitiger Vectorizer, damit wir eigene Embeddings
    (vectors={"default": [...]}) mitgeben können.
    """
    cols = client.collections.list_all()
    if COLLECTION_NAME in cols:
        client.collections.delete(COLLECTION_NAME)

    client.collections.create(
        name=COLLECTION_NAME,
        properties=[
            Property(name="title", data_type=DataType.TEXT),
            Property(name="url", data_type=DataType.TEXT),
            Property(name="hostname", data_type=DataType.TEXT),
            Property(name="timestamp", data_type=DataType.DATE),
            Property(name="description", data_type=DataType.TEXT),
            Property(name="keywords", data_type=DataType.TEXT),
            Property(name="lang", data_type=DataType.TEXT),
            Property(name="h1", data_type=DataType.TEXT),
            Property(name="h2", data_type=DataType.TEXT_ARRAY),
            Property(name="text", data_type=DataType.TEXT),
        ],
        # kein serverseitiger Vektorisierer → wir schicken die Vektoren selbst
        # (mit deinem /upload, der SentenceTransformers nutzt)
        # Weaviate 1.32 akzeptiert dann vectors={"default": [...]}
        # Falls du named vectors brauchst, können wir das später umstellen.
    )
    return {"ok": True, "message": f"Collection '{COLLECTION_NAME}' recreated"}

@app.get("/health")
def health(): return {"ok": True}

def _to_iso_z(ts):
    if ts is None: return None
    if isinstance(ts, datetime):
        s = ts.replace(microsecond=0).isoformat()
        return s if s.endswith("Z") else s.replace("+00:00", "Z")
    if isinstance(ts, str): return ts
    return str(ts)

def _embed_for_doc(a: Article) -> np.ndarray:
    # einfacher, aber wirksam: concat wichtiger Felder
    parts = [a.title or "", a.description or "", a.h1 or "",
             " ".join(a.h2 or []) if a.h2 else "", a.text or ""]
    blob = "\n".join(p for p in parts if p)
    vec = emb_model.encode(f"passage: {blob}", normalize_embeddings=True)
    return vec

def _embed_for_query(q: str) -> np.ndarray:
    return emb_model.encode(f"query: {q}", normalize_embeddings=True)

@app.post("/upload")
async def upload_article(article: Article):
    try:
        props = article.model_dump(mode="json", exclude_none=True)
        if isinstance(props.get("h2"), str):
            props["h2"] = [props["h2"]]
        if isinstance(props.get("keywords"), list):
            props["keywords"] = ", ".join(map(str, props["keywords"]))
        if "timestamp" in props:
            props["timestamp"] = _to_iso_z(props["timestamp"])

        # ➜ Embedding lokal berechnen & mitspeichern
        vec = _embed_for_doc(article)
        article_id = str(uuid.uuid4())
        client.collections.get(COLLECTION_NAME).data.insert(
            uuid=article_id,
            properties=props,
            #vectors={"default": vec.tolist()}
            vector=vec.tolist()
        )
        print(f"📥 Gespeichert: {props.get('title','(ohne Titel)')} ({article_id})")
        return {"status": "ok", "uuid": article_id}
    except weaviate.exceptions.WeaviateBaseError as e:
        detail = getattr(getattr(e, "response", None), "text", str(e))
        print("❌ Weaviate error:", detail)
        raise HTTPException(status_code=502, detail={"weaviate": detail})
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# BM25-Baseline (ohne Vektor)
@app.get("/search")
def search(q: str = Query(..., min_length=2), limit: int = 8):
    coll = client.collections.get(COLLECTION_NAME)
    res = coll.query.bm25(
        query=q, limit=limit,
        query_properties=["title","description","h1","h2","text"],
        return_properties=["title","url","description","h1","h2","timestamp"]
    )
    hits = []
    for o in (getattr(res, "objects", None) or []):
        p = o.properties or {}
        s = getattr(getattr(o, "metadata", None), "score", None)
        hits.append({"title": p.get("title"), "url": p.get("url"),
                     "description": p.get("description"), "h1": p.get("h1"),
                     "h2": p.get("h2"), "timestamp": p.get("timestamp"),
                     "score": s})
    return {"query": q, "count": len(hits), "results": hits}

# ➜ Semantische Suche (Vektor)
@app.get("/semantic_search")
def semantic_search(q: str = Query(..., min_length=2), limit: int = 8):
    vec = _embed_for_query(q)
    coll = client.collections.get(COLLECTION_NAME)
    res = coll.query.near_vector(
        near_vector=vec.tolist(),
        limit=limit,
        return_properties=["title","url","description","h1","h2","timestamp"]
    )
    hits = []
    for o in (getattr(res, "objects", None) or []):
        p = o.properties or {}
        d = getattr(getattr(o, "metadata", None), "distance", None)
        hits.append({"title": p.get("title"), "url": p.get("url"),
                     "description": p.get("description"), "h1": p.get("h1"),
                     "h2": p.get("h2"), "timestamp": p.get("timestamp"),
                     "distance": d})
    return {"query": q, "count": len(hits), "results": hits}

@app.get("/debug/count")
def debug_count():
    agg = client.collections.get(COLLECTION_NAME).aggregate.over_all(total_count=True)
    return {"count": agg.total_count}
