"""One-time build of the PIPEDA law index:  python -m app.rag.build_index [--force]"""

import argparse
import json
import logging

from app.rag.embed import build_index

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="rebuild even if nothing changed")
    print(json.dumps(build_index(force=ap.parse_args().force), indent=2))
