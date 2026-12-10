#!/usr/bin/env python3
# EarthSpeak validator (segments/prompts/labels/recording/dataset)
import argparse, json, sys, pathlib
from jsonschema import Draft7Validator

here = pathlib.Path(__file__).resolve().parent.parent
schemas = {
  "recording": json.loads((here / "schemas" / "recording.schema.json").read_text()),
  "segments": json.loads((here / "schemas" / "segments.schema.json").read_text()),
  "prompts": json.loads((here / "schemas" / "prompts_line.schema.json").read_text()),
  "labels": json.loads((here / "schemas" / "labels_line.schema.json").read_text()),
  "dataset": json.loads((here / "schemas" / "dataset.schema.json").read_text())
}

def validate_json(obj, kind):
  Draft7Validator(schemas[kind]).validate(obj)

def validate_file(path, kind, jsonl=False):
  p = pathlib.Path(path)
  if jsonl:
    n = 0
    with p.open("r", encoding="utf-8") as f:
      for line in f:
        t = line.strip()
        if not t:
          continue
        validate_json(json.loads(t), kind)
        n += 1
    print(f"OK: {path} ({n} lines valid)")
  else:
    obj = json.loads(p.read_text())
    validate_json(obj, kind)
    print(f"OK: {path} is valid")

def main():
  ap = argparse.ArgumentParser(description="EarthSpeak export validator")
  ap.add_argument("--segments")
  ap.add_argument("--prompts")
  ap.add_argument("--labels")
  ap.add_argument("--recording")
  ap.add_argument("--dataset")
  args = ap.parse_args()
  try:
    if args.segments:  validate_file(args.segments, "segments", jsonl=False)
    if args.prompts:   validate_file(args.prompts, "prompts", jsonl=True)
    if args.labels:    validate_file(args.labels, "labels", jsonl=True)
    if args.recording: validate_file(args.recording, "recording", jsonl=False)
    if args.dataset:   validate_file(args.dataset, "dataset", jsonl=False)
    if not any([args.segments, args.prompts, args.labels, args.recording, args.dataset]):
      print("Nothing to validate. Use one of the flags.")
      return 1
  except Exception as e:
    print(f"Validation FAILED: {e}")
    return 2
  return 0

if __name__ == "__main__":
  raise SystemExit(main())
