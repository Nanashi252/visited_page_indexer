# car_index_test200.py
# Indexiert TREC CAR test200 Paragraphs in Weaviate (BM25 + optional Vektor)
# pip install trec-car-tools sentence-transformers weaviate-client python-dotenv tqdm

import os, uuid, argparse
from dotenv import load_dotenv
from tqdm import tqdm

import weaviate
from weaviate.auth import AuthApiKey
from weaviate.classes.config import Property, DataType, Configure

from trec_car.read_data import iter_paragraphs, ParaText

# Optional Embeddings
try:
    from sentence_transformers import SentenceTransformer
except ImportError:
    SentenceTransformer = None


def paragraph_to_text(para) -> str:
    # Nimmt nur sichtbaren Text (ohne Links etc.)
    parts = []
    for b in para.bodies:
        if isinstance(b, ParaText):
            parts.append(b.text)
    return " ".join(parts).strip()


def ensure_collection(client, name: str, with_vectors: bool):
    cols = client.collections.list_all()
    if name in cols:
        print(f"✅ Collection '{name}' existiert bereits.")
        return
    print(f"🧱 Erzeuge Collection '{name}' …")
    client.collections.create(
        name=name,
        properties=[
            Property(name="pid", data_type=DataType.TEXT),
            Property(name="text", data_type=DataType.TEXT),
        ],
        # Kein serverseitiger Vectorizer – wir schicken (falls gewünscht) selbst Vektoren mit
        vectorizer_config=Configure.Vectorizer.none() if with_vectors else None,
    )
    print("✅ Collection angelegt.")


def main():
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--paragraphs", required=True, help="Pfad: test200.cbor-paragraphs.cbor")
    ap.add_argument("--collection", default="CAR_test200", help="Weaviate-Collection-Name")
    ap.add_argument("--batch", type=int, default=256, help="Batchgröße für BM25-only insert_many")
    ap.add_argument("--embed", action="store_true", help="lokale Embeddings mitschreiben")
    args = ap.parse_args()

    WEAVIATE_URL = os.getenv("WEAVIATE_URL")
    WEAVIATE_API_KEY = os.getenv("WEAVIATE_API_KEY")
    if not WEAVIATE_URL or not WEAVIATE_API_KEY:
        raise SystemExit("Bitte WEAVIATE_URL und WEAVIATE_API_KEY in .env setzen.")

    client = weaviate.connect_to_weaviate_cloud(
        cluster_url=WEAVIATE_URL,
        auth_credentials=AuthApiKey(WEAVIATE_API_KEY),
    )

    try:
        ensure_collection(client, args.collection, with_vectors=args.embed)
        coll = client.collections.get(args.collection)

        # Optionales Embedding-Modell
        model = None
        if args.embed:
            if SentenceTransformer is None:
                raise SystemExit("sentence-transformers fehlt. 'pip install sentence-transformers'")
            print("🧠 Lade Embedding-Modell (all-MiniLM-L6-v2)…")
            model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

        # Schon vorhandene Anzahl
        existing = coll.aggregate.over_all(total_count=True).total_count or 0
        if existing > 0:
            print(f"ℹ️  '{args.collection}' enthält bereits {existing} Objekte. Es werden weitere hinzugefügt (keine Dedupe).")

        # Indexieren
        print(f"📥 Lese Paragraphs aus {args.paragraphs} …")
        batch_plain = []
        inserted = 0

        with open(args.paragraphs, "rb") as f:
            for para in tqdm(iter_paragraphs(f), desc="Indexing"):
                pid = para.para_id
                text = paragraph_to_text(para)
                if not text:
                    continue

                if model:
                    vec = model.encode(text, normalize_embeddings=True).tolist()
                    # einzelne Inserts (stabil bei Vektor)
                    coll.data.insert(
                        uuid=str(uuid.uuid4()),
                        properties={"pid": pid, "text": text},
                        vector=vec,
                    )
                    inserted += 1
                else:
                    # BM25-only: batching via insert_many
                    batch_plain.append({"uuid": str(uuid.uuid4()),
                                        "properties": {"pid": pid, "text": text}})
                    if len(batch_plain) >= args.batch:
                        coll.data.insert_many(batch_plain)
                        inserted += len(batch_plain)
                        batch_plain.clear()

        if not model and batch_plain:
            coll.data.insert_many(batch_plain)
            inserted += len(batch_plain)

        total = coll.aggregate.over_all(total_count=True).total_count or 0
        print(f"✅ Fertig. Neu indexiert: {inserted} — Gesamt in '{args.collection}': {total}")

    finally:
        client.close()


if __name__ == "__main__":
    main()
