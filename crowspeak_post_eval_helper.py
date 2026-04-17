
#!/usr/bin/env python3
"""
CrowSpeak: Post Eval Helper
---------------------------------
Posts evaluation metrics + confusion counts to the dashboard endpoint
`/api/eval/ingest` so the `/metrics` page updates automatically.

Usage (simple):
    python crowspeak_post_eval_helper.py \
        --api http://localhost:3000 \"
        --model-name "crowspeak-ml-v2:ft-demo" \"
        --ytrue y_true.json --ypred y_pred.json

Or provide precomputed metrics/confusion:
    python crowspeak_post_eval_helper.py \"
        --api http://localhost:3000 \"
        --model-name "run-123" \"
        --metrics metrics.json --confusion confusion.json

Where:
  - y_true.json / y_pred.json are lists of class labels (strings)
  - metrics.json is a list of objects: {"metric":"f1","class":"alarm/mobbing","value":0.78}
  - confusion.json is a list of objects: {"actual":"alarm/mobbing","predicted":"flat_caw","count":8}
"""

import argparse, json, sys, os
from collections import Counter
from typing import List, Dict, Any

def _maybe_import_sklearn():
    try:
        from sklearn.metrics import classification_report, confusion_matrix, accuracy_score, precision_recall_fscore_support
        return classification_report, confusion_matrix, accuracy_score, precision_recall_fscore_support
    except Exception as e:
        return None, None, None, None

def _load_json_list(path: str):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data

def build_from_y(y_true: List[str], y_pred: List[str]) -> Dict[str, Any]:
    """Build metrics + confusion rows from raw label lists."""
    cr, cm_fn, acc_fn, prfs = _maybe_import_sklearn()
    labels = sorted(list(set(y_true) | set(y_pred)))
    metrics = []
    confusion = []

    if cm_fn is not None:
        import numpy as np
        cm = cm_fn(y_true, y_pred, labels=labels)
        for i, a in enumerate(labels):
            for j, p in enumerate(labels):
                c = int(cm[i, j])
                if c > 0:
                    confusion.append({"actual": a, "predicted": p, "count": c})
        # macro accuracy, precision, recall, f1
        acc = float(acc_fn(y_true, y_pred))
        precision, recall, f1, _ = prfs(y_true, y_pred, labels=labels, average="macro", zero_division=0.0)
        metrics.extend([
            {"metric":"accuracy","class":"macro","value":acc},
            {"metric":"precision","class":"macro","value":float(precision)},
            {"metric":"recall","class":"macro","value":float(recall)},
            {"metric":"f1","class":"macro","value":float(f1)},
        ])
        # per-class f1
        precision_c, recall_c, f1_c, _ = prfs(y_true, y_pred, labels=labels, average=None, zero_division=0.0)
        for cls, f1v in zip(labels, f1_c):
            metrics.append({"metric":"f1","class":cls,"value":float(f1v)})
    else:
        # minimal fallback
        counts = Counter(zip(y_true, y_pred))
        for (a,p), c in counts.items():
            confusion.append({"actual": a, "predicted": p, "count": int(c)})
        # macro accuracy only
        correct = sum(1 for a,p in zip(y_true, y_pred) if a==p)
        acc = correct / max(1, len(y_true))
        metrics.append({"metric":"accuracy","class":"macro","value":float(acc)})

    return {"metrics": metrics, "confusion": confusion}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", required=True, help="Base URL of dashboard (e.g., http://localhost:3000)")
    ap.add_argument("--model-name", required=True, help="Run/model identifier for the metrics row")
    ap.add_argument("--notes", default="", help="Optional notes stored with this run")

    # Option A: raw labels
    ap.add_argument("--ytrue", help="Path to JSON list of y_true labels")
    ap.add_argument("--ypred", help="Path to JSON list of y_pred labels")

    # Option B: precomputed
    ap.add_argument("--metrics", help="Path to metrics JSON list")
    ap.add_argument("--confusion", help="Path to confusion JSON list")

    args = ap.parse_args()

    if args.ytrue and args.ypred:
        y_true = _load_json_list(args.ytrue)
        y_pred = _load_json_list(args.ypred)
        if not isinstance(y_true, list) or not isinstance(y_pred, list):
            print("ytrue/ypred must be JSON arrays of strings", file=sys.stderr)
            sys.exit(2)
        built = build_from_y(y_true, y_pred)
        metrics = built["metrics"]
        confusion = built["confusion"]
    elif args.metrics and args.confusion:
        metrics = _load_json_list(args.metrics)
        confusion = _load_json_list(args.confusion)
    else:
        print("Provide either --ytrue/--ypred OR --metrics/--confusion", file=sys.stderr)
        sys.exit(2)

    payload = {
        "model_name": args.model_name,
        "notes": args.notes,
        "metrics": metrics,
        "confusion": confusion
    }

    import urllib.request
    import urllib.error

    url = args.api.rstrip("/") + "/api/eval/ingest"
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type":"application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read().decode("utf-8")
            print("Posted metrics:", body)
    except urllib.error.HTTPError as e:
        print("Server returned error:", e.code, e.read().decode("utf-8"), file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print("Failed to post metrics:", repr(e), file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()
