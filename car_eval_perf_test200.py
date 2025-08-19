# car_eval_perf_test200.py
import os, csv, time, argparse, statistics as stats
from dotenv import load_dotenv
import weaviate
from weaviate.auth import AuthApiKey
from sentence_transformers import SentenceTransformer
from trec_car.read_data import iter_outlines

def connect(url, key):
    return weaviate.connect_to_weaviate_cloud(cluster_url=url, auth_credentials=AuthApiKey(key))

def load_topics_from_qrels(qrels_path, limit=None):
    seen, topics = set(), []
    with open(qrels_path, encoding="utf-8") as f:
        tsv = csv.reader(f, delimiter="\t")
        for row in tsv:
            if not row: continue
            topic_id = row[0].strip()
            if not topic_id or topic_id in seen: 
                continue
            seen.add(topic_id); topics.append(topic_id)
            if limit and len(topics) >= limit: break
    return topics

def load_queries_from_outlines(outlines_cbor, limit=None):
    """Baut natürlichere Query-Strings: 'Page / Heading / Subheading'."""
    queries = []
    with open(outlines_cbor, "rb") as f:   # statt open_file()
        for page in iter_outlines(f):
            page_title = page.page_name
            queries.append(page_title)
            for sec in page.child_sections:
                queries.append(f"{page_title} / {sec.heading}")
                for sub in sec.child_sections:
                    queries.append(f"{page_title} / {sec.heading} / {sub.heading}")
            if limit and len(queries) >= limit:
                break
    dedup, seen = [], set()
    for q in queries:
        if q not in seen:
            seen.add(q)
            dedup.append(q)
        if limit and len(dedup) >= limit:
            break
    return dedup

def bench(coll, topics, model, limit, runs=200, mode="bm25"):
    times = []
    pool = topics[:50] if len(topics) > 50 else topics
    for i in range(runs):
        qtext = pool[i % len(pool)]
        t0 = time.perf_counter()
        if mode == "bm25":
            coll.query.bm25(query=qtext, limit=limit, query_properties=["text"], return_properties=["pid"])
        else:
            vec = model.encode(qtext, normalize_embeddings=True)
            coll.query.near_vector(near_vector=vec.tolist(), limit=limit, return_properties=["pid"])
        dt = (time.perf_counter() - t0) * 1000.0
        times.append(dt)
    times.sort()
    avg = stats.mean(times)
    p95 = times[int(runs * 0.95)]
    p99 = times[max(0, int(runs * 0.99) - 1)]
    return avg, p95, p99

def main():
    load_dotenv()
    URL  = os.getenv("WEAVIATE_URL")
    KEY  = os.getenv("WEAVIATE_API_KEY")
    COLL = os.getenv("COLLECTION_NAME_CAR", "CAR_test200")

    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["qrels","outlines"], default="outlines",
                    help="Quelle der Queries: qrels=TopicIDs, outlines=aus outlines.cbor (empfohlen)")
    ap.add_argument("--qrels", help="Pfad CAR qrels (für --mode qrels)")
    ap.add_argument("--outlines", help="Pfad outlines.cbor (für --mode outlines)")
    ap.add_argument("--limit", type=int, default=10)
    ap.add_argument("--runs", type=int, default=200)
    ap.add_argument("--max_queries", type=int, default=500)
    args = ap.parse_args()

    if args.mode == "qrels":
        if not args.qrels: raise SystemExit("--qrels fehlt (bei --mode qrels).")
        topics = load_topics_from_qrels(args.qrels, limit=args.max_queries)
    else:
        if not args.outlines: raise SystemExit("--outlines fehlt (bei --mode outlines).")
        topics = load_queries_from_outlines(args.outlines, limit=args.max_queries)

    if not topics:
        raise SystemExit("Keine Topics/Queries geladen – prüfe Pfade und Dateien.")

    client = connect(URL, KEY)
    model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    try:
        coll = client.collections.get(COLL)
        print("==== F3 – Performance (ms) ====")
        avg, p95, p99 = bench(coll, topics, model, args.limit, runs=args.runs, mode="bm25")
        print(f"BM25   → avg={avg:.1f}  p95={p95:.1f}  p99={p99:.1f}")
        avg, p95, p99 = bench(coll, topics, model, args.limit, runs=args.runs, mode="vec")
        print(f"VECTOR → avg={avg:.1f}  p95={p95:.1f}  p99={p99:.1f}")
    finally:
        client.close()

if __name__ == "__main__":
    main()
