# car_eval_test200.py
import os, csv, math, argparse
from dotenv import load_dotenv
import weaviate
from weaviate.auth import AuthApiKey
from sentence_transformers import SentenceTransformer

def precision_at_k(retrieved, relevant, k):
    if k <= 0: return 0.0
    rk = retrieved[:k]
    return len(set(rk) & relevant) / k

def recall_at_k(retrieved, relevant, k):
    if not relevant: return 0.0
    rk = retrieved[:k]
    return len(set(rk) & relevant) / len(relevant)

def f1(p, r): return 0.0 if (p+r)==0 else 2*p*r/(p+r)

def ndcg_at_k(retrieved, relevant, k):
    dcg = 0.0
    for i, d in enumerate(retrieved[:k]):
        if d in relevant:
            dcg += 1.0 / math.log2(i+2)
    idcg = sum(1.0 / math.log2(i+2) for i in range(min(len(relevant), k)))
    return (dcg/idcg) if idcg>0 else 0.0

def load_qrels(path):
    rel = {}
    with open(path, encoding="utf-8") as f:
        r = csv.reader(f, delimiter="\t")
        for row in r:
            if not row: continue
            # akzeptiere auch whitespace-getrennt
            if len(row) < 4:
                row = " ".join(row).split()
                if len(row) < 4: continue
            qid, _, pid, label = row[0], row[1], row[2], row[3]
            try:
                if int(label) > 0:
                    rel.setdefault(qid, set()).add(pid)
            except ValueError:
                continue
    return rel

def load_queries_from_qrels(qrels):
    # Für CAR test200 haben wir keine Query-Texte; nutze qid direkt
    # (oft ist qid ein "Page/Section Pfad"). Für BM25 ist das nicht perfekt,
    # aber für konsistenten Vergleich okay.
    return {qid: qid for qid in qrels.keys()}

def connect(url, key):
    return weaviate.connect_to_weaviate_cloud(
        cluster_url=url, auth_credentials=AuthApiKey(key)
    )

def bm25_ids(coll, query, k):
    res = coll.query.bm25(
        query=query, limit=k,
        query_properties=["text"],
        return_properties=["pid"]
    )
    ids = []
    for o in (getattr(res, "objects", None) or []):
        p = o.properties or {}
        pid = p.get("pid")
        if pid: ids.append(pid)
    return ids

def vector_ids(coll, vec, k):
    res = coll.query.near_vector(
        near_vector=vec, limit=k, return_properties=["pid"]
    )
    ids = []
    for o in (getattr(res, "objects", None) or []):
        p = o.properties or {}
        pid = p.get("pid")
        if pid: ids.append(pid)
    return ids

def main():
    load_dotenv()
    URL = os.getenv("WEAVIATE_URL")
    KEY = os.getenv("WEAVIATE_API_KEY")
    COLL = os.getenv("COLLECTION_NAME_CAR", "CAR_test200")

    ap = argparse.ArgumentParser()
    ap.add_argument("--qrels", required=True)
    ap.add_argument("--k", type=int, default=20)
    ap.add_argument("--max_queries", type=int, default=1000)
    ap.add_argument("--skip_queries_without_rels", action="store_true")
    ap.add_argument("--collection", default=COLL)
    ap.add_argument("--embed-queries", action="store_true",
                    help="Wenn gesetzt: berechne Query-Embeddings (VECTOR-Suche).")
    args = ap.parse_args()

    if not URL or not KEY:
        raise SystemExit("WEAVIATE_URL/WEAVIATE_API_KEY fehlen (.env).")

    qrels = load_qrels(args.qrels)
    queries = load_queries_from_qrels(qrels)
    # ggf. limitieren
    if args.max_queries:
        queries = dict(list(queries.items())[:args.max_queries])

    client = connect(URL, KEY)
    model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2") if args.embed_queries else None

    try:
        coll = client.collections.get(args.collection)

        metrics = {"bm25": {"P": [], "R": [], "F": [], "N": []}}
        if model:
            metrics["vec"] = {"P": [], "R": [], "F": [], "N": []}

        evaluated = 0
        skipped_no_rels = 0
        not_in_index = 0

        for qid, qtext in queries.items():
            rel = qrels.get(qid, set())
            if args.skip_queries_without_rels and not rel:
                skipped_no_rels += 1
                continue

            # BM25
            bm_ids = bm25_ids(coll, qtext, args.k)
            # es kann sein, dass kaum pids dieser qrels in deinem Teilindex sind:
            rel_in_index = rel  # optional: vorher gegen Index-Liste prüfen
            p = precision_at_k(bm_ids, rel_in_index, args.k)
            r = recall_at_k(bm_ids, rel_in_index, args.k)
            f = f1(p, r)
            n = ndcg_at_k(bm_ids, rel_in_index, args.k)
            for k_, v in zip(("P","R","F","N"), (p,r,f,n)):
                metrics["bm25"][k_].append(v)

            # VECTOR
            if model:
                qvec = model.encode(qtext, normalize_embeddings=True).tolist()
                ve_ids = vector_ids(coll, qvec, args.k)
                p = precision_at_k(ve_ids, rel_in_index, args.k)
                r = recall_at_k(ve_ids, rel_in_index, args.k)
                f = f1(p, r)
                n = ndcg_at_k(ve_ids, rel_in_index, args.k)
                for k_, v in zip(("P","R","F","N"), (p,r,f,n)):
                    metrics["vec"][k_].append(v)

            evaluated += 1
            if evaluated % 100 == 0:
                print(f"… {evaluated} Queries evaluiert")

        def avg(lst): return sum(lst)/len(lst) if lst else 0.0

        print("\n==== F2 – Suchqualität (Macro) ====")
        print(f"Anzahl ausgewertete Queries: {evaluated}")
        for name in metrics.keys():
            print(f"{name.upper():>5}  P@{args.k}: {avg(metrics[name]['P']):.3f}  "
                  f"R@{args.k}: {avg(metrics[name]['R']):.3f}  "
                  f"F1@{args.k}: {avg(metrics[name]['F']):.3f}  "
                  f"nDCG@{args.k}: {avg(metrics[name]['N']):.3f}")
        if args.skip_queries_without_rels:
            print(f"\nÜbersprungen (keine Relevanzen in Qrels): {skipped_no_rels}")

    finally:
        client.close()

if __name__ == "__main__":
    main()
