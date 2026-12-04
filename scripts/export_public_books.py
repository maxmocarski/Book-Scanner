"""Export every BookBridge public catalog and its photos into a new fixture directory."""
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
        records = []
        photo_count = 0
        for number, library in enumerate(pages(base, "/public/libraries", "libraries"), 1):
            path = "/public/libraries/" + quote(library["id"], safe="") + "/books"
            seen = set()
            for book in pages(base, path, "books"):
                if book["id"] in seen:
                    raise ValueError("Catalog changed during export. Run the export again.")
                seen.add(book["id"])
                record = {key: book[key] for key in ("title", "author", "isbn", "shelf", "shelf_position")}
                record.update(library=number, images=[])
                prefix = path + "/" + quote(book["id"], safe="") + "/images/"
                for index, image in enumerate(book["images"], 1):
                    url = image["url"]
                    if not url.startswith(prefix) or not url[len(prefix):].isdecimal():
                        raise ValueError("Unexpected public image URL")
                    with urlopen(base + url, timeout=60) as response:
                        data = response.read()
                    if not data.startswith(b"\xff\xd8\xff"):
                        raise ValueError(f"Expected a JPEG from {url}")
                    relative = f"photos/book-{len(records)+1:05d}/{index}.jpg"
                    destination = root / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(data)
                    record["images"].append({"view": image["view"], "file": relative})
                    photo_count += 1
                records.append(record)
            if len(seen) != library["books"]:
                raise ValueError("Public book count changed during export. Run the export again.")
        (root / "books.json").write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        root.rename(output)
    print(f"Exported {len(records)} books and {photo_count} photos to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:8503")
    parser.add_argument("--output", type=Path, default=Path("test-books"))
    args = parser.parse_args()
    export(args.base.rstrip("/"), args.output)
