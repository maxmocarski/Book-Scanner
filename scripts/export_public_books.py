"""Export photos from every public BookBridge catalog into a new fixture directory."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import quote
from urllib.request import urlopen


def pages(base, path, key):
    offset = 0
    while True:
        with urlopen(f"{base}{path}?offset={offset}", timeout=60) as response:
            page = json.load(response)
        yield from page[key]
        following = page["next_offset"]
        if following is None:
            return
        if following <= offset:
            raise ValueError("Catalog returned a repeated page")
        offset = following


def export(base, output):
    if output.exists():
        raise SystemExit(f"Choose a new output directory. {output} already exists.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as temporary:
        root = Path(temporary) / "books"
        root.mkdir()
        book_count = 0
        photo_count = 0
        for library in pages(base, "/public/libraries", "libraries"):
            path = "/public/libraries/" + quote(library["id"], safe="") + "/books"
            seen = set()
            for book in pages(base, path, "books"):
                if book["id"] in seen:
                    raise ValueError("Catalog changed during export. Run the export again.")
                seen.add(book["id"])
                book_count += 1
                prefix = path + "/" + quote(book["id"], safe="") + "/images/"
                for image in book["images"]:
                    url = image["url"]
                    if not url.startswith(prefix) or not url[len(prefix):].isdecimal():
                        raise ValueError("Unexpected public image URL")
                    with urlopen(base + url, timeout=60) as response:
                        data = response.read()
                    if not data.startswith(b"\xff\xd8\xff"):
                        raise ValueError(f"Expected a JPEG from {url}")
                    view = image["view"]
                    if view not in {"front", "spine", "back"}:
                        raise ValueError(f"Unexpected photo view: {view}")
                    relative = f"book-{book_count:05d}/{view}.jpg"
                    destination = root / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(data)
                    photo_count += 1
            if len(seen) != library["books"]:
                raise ValueError("Public book count changed during export. Run the export again.")
        root.rename(output)
    print(f"Exported {photo_count} photos from {book_count} catalog books to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8503")
    parser.add_argument("--output", type=Path, default=Path("test-photos"))
    args = parser.parse_args()
    export(args.base.rstrip("/"), args.output)
