"""Step 1: upload the benchmark PDFs (eval/corpus/*.pdf) as the eval user. Skips files already indexed."""
from common import CORPUS, Api, load


def main():
    api = Api()
    wanted = sorted({g["source_doc"] for g in load("golden_qa.json")})
    have = {d["filename"] for d in api.documents() if d["status"] == "ready"}
    for name in wanted:
        if name in have:
            print(f"skip     {name} (already ready)")
            continue
        pdf = CORPUS / name
        if not pdf.exists():
            print(f"MISSING  {pdf}  <- copy the PDF there, with exactly this filename")
            continue
        status, body, dt = api.upload(pdf)
        info = f"{body.get('page_count')} pages" if status == 200 else body.get("detail")
        print(f"{'ok      ' if status == 200 else 'FAILED  '} {name}  {info}  {dt:.1f}s")


if __name__ == "__main__":
    main()
