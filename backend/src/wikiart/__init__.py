import argparse
import os


def main() -> None:
    parser = argparse.ArgumentParser(description="WikiArt data API")
    parser.add_argument("--host", default=os.environ.get("WIKIART_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("WIKIART_PORT", "41000")))
    parser.add_argument("--reload", action="store_true")
    args = parser.parse_args()

    import uvicorn

    uvicorn.run("wikiart.app:app", host=args.host, port=args.port, reload=args.reload)
