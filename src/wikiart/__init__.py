import argparse


def main() -> None:
    parser = argparse.ArgumentParser(description="WikiArt parquet viewer")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    from wikiart.app import app

    app.run(host=args.host, port=args.port, debug=args.debug, threaded=True)
