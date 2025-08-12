import os
import uuid
from fastapi import FastAPI
from dotenv import load_dotenv
from contextlib import asynccontextmanager
import weaviate
from weaviate.auth import AuthApiKey
from weaviate.classes.config import Property, DataType, Configure 
from fastapi.middleware.cors import CORSMiddleware
from models import Article
from typing import List, Optional
from fastapi import Query
from fastapi import HTTPException
from datetime import datetime

#Hier wird die Verbindung zu Weaviate hergestellt und der fastapi server definiert

load_dotenv()

WEAVIATE_URL = os.getenv("WEAVIATE_URL")
WEAVIATE_API_KEY = os.getenv("WEAVIATE_API_KEY")

COLLECTION_NAME = "WebArticle"
client = None

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], 
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    global client
    print("🔌 Verbinde mit Weaviate...")

    client = weaviate.connect_to_weaviate_cloud(
        cluster_url=WEAVIATE_URL,
        auth_credentials=AuthApiKey(WEAVIATE_API_KEY)
    )

    try:
        collections = client.collections.list_all()
        if COLLECTION_NAME not in collections:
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
                    Property(name="text", data_type=DataType.TEXT)
                ],
                vectorizer_config = Configure.Vectorizer.none()
            )   
            print("✅ Collection erstellt.")
        else:
            print("✅ Collection vorhanden.")

        yield
    finally:
        print("🔌 Verbindung zu Weaviate wird geschlossen...")
        client.close()  

app.router.lifespan_context = lifespan

@app.get("/health")
def health():
    return {"ok": True}

def _to_iso_z(ts):
    if ts is None:
        return None
    if isinstance(ts, datetime):
        s = ts.replace(microsecond=0).isoformat()
        return s if s.endswith("Z") else s.replace("+00:00", "Z")
    if isinstance(ts, str):
        return ts
    return str(ts)

@app.post("/upload")
async def upload_article(article: Article):
    try:
        props = article.model_dump(mode="json", exclude_none=True)

        # Normalize types to match schema:
        if isinstance(props.get("h2"), str):
            props["h2"] = [props["h2"]]
        if isinstance(props.get("keywords"), list):
            props["keywords"] = ", ".join(map(str, props["keywords"]))
        if "timestamp" in props:
            props["timestamp"] = _to_iso_z(props["timestamp"])

        article_id = str(uuid.uuid4())
        coll = client.collections.get(COLLECTION_NAME)
        coll.data.insert(uuid=article_id, properties=dict(props))

        print(f"📥 Gespeichert: {props.get('title','(ohne Titel)')} ({article_id})")
        return {"status": "ok", "uuid": article_id}

    except weaviate.exceptions.UnexpectedStatusCodeError as e:
        # Zeige den echten Fehler von Weaviate
        try:
            detail = e.response.json()
        except Exception:
            try:
                detail = e.response.text
            except Exception:
                detail = str(e)
        print("❌ Weaviate error:", detail)
        raise HTTPException(status_code=502, detail={"weaviate": detail})

    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))
    

@app.get("/search")
def search(q: str = Query(..., min_length=2), limit: int = 5):
    try:
        coll = client.collections.get(COLLECTION_NAME)
        result = coll.query.bm25(
            query=q,
            query_properties=["title", "description", "h1", "h2", "text"], 
            return_properties=["title", "url", "description", "h1", "h2", "timestamp"],
            limit=limit
        )

        hits = []
        for obj in getattr(result, "objects", []) or []:
            props = getattr(obj, "properties", {}) or {}
            score = getattr(getattr(obj, "metadata", None), "score", None)
            hits.append({
                "title": props.get("title"),
                "url": props.get("url"),
                "description": props.get("description"),
                "h1": props.get("h1"),
                "h2": props.get("h2"),
                "timestamp": props.get("timestamp"),
                "score": score
            })
        return {"query": q, "count": len(hits), "results": hits}
    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/debug/count")
def debug_count():
    try:
        coll = client.collections.get(COLLECTION_NAME)
        agg = coll.aggregate.over_all(total_count=True)
        return {"count": agg.total_count}
    except Exception as e:
        import traceback; traceback.print_exc()
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/debug/list")
def debug_list(limit: int = 10):
    coll = client.collections.get(COLLECTION_NAME)
    res = coll.query.fetch_objects(
        limit=limit,
        return_properties=["title","url","text"]
    )
    return [{"title": o.properties.get("title"), "url": o.properties.get("url")} for o in (res.objects or [])]



# --- DEBUG ENDPOINTS to be deleted!!!
"""
@app.get("/debug/env")
def debug_env():
    return {
        "weaviate_url": WEAVIATE_URL,
        "collection_name": COLLECTION_NAME
    }

@app.get("/debug/collections")
def debug_collections():
    cols = client.collections.list_all()
    return {"collections": cols}

@app.post("/admin/create_if_missing")
def admin_create_if_missing():
    cols = client.collections.list_all()
    if COLLECTION_NAME in cols:
        return {"ok": True, "message": f"'{COLLECTION_NAME}' already exists"}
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
        vector_config=[Configure.NamedVectors.none(name="default")]
    )
    return {"ok": True, "message": f"created '{COLLECTION_NAME}'"}
"""