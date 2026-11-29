"""
Build mock data for the v2 frontend mockup from the legacy digest markdown.

Reads every summaries/**/daily_digest_YYYY-MM-DD.md, parses each paper block
into a paper object, lightly normalises tags (case, hyphens, plurals, a few
known aliases) and writes:

    public/mock/index.json          list of all papers (light fields)
    public/mock/tags.json           canonical tags with counts and aliases
    public/mock/papers/<id>.json    one full paper object per file

The Brainstorming section of the legacy format is dropped on purpose: the v2
paper object only keeps Main Problem, Main Idea (+ analogy), Main Results and
Conclusion & Future Work.

Usage (from the repo root):
    python frontend/scripts/build_mock_data.py [--src summaries] [--out frontend/public/mock]
"""
import glob
import json
import os
import re
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SUMMARIES = os.path.join(ROOT, "summaries")
OUT = os.path.join(ROOT, "frontend", "public", "mock")

# Known synonyms collapsed onto one normalised key.
KEY_ALIASES = {
    "large language model": "llm",
    "multimodal large language model": "mllm",
    "multimodal llm": "mllm",
    "vision language model": "vlm",
    "vision language action model": "vla",
    "vision language action": "vla",
    "state space model": "ssm",
    "benchmarking": "benchmark",
    "multi modal": "multimodal",
    "multi modal ai": "multimodal ai",
}

SECTION_RE = re.compile(r"^### (I|II|III|IV|V)\. ", re.M)


def norm_key(tag):
    k = tag.strip().strip(".").lower()
    k = re.sub(r"[-_/]+", " ", k)
    k = re.sub(r"[^\w\s+.]", "", k)
    k = re.sub(r"\s+", " ", k).strip()
    words = k.split(" ")
    if words and len(words[-1]) > 3 and words[-1].endswith("s") and not words[-1].endswith("ss"):
        words[-1] = words[-1][:-1]
    k = " ".join(words)
    return KEY_ALIASES.get(k, k)


def section(block, start, end_markers):
    i = block.find(start)
    if i < 0:
        return ""
    i = block.find("\n", i) + 1
    j = len(block)
    for m in end_markers:
        k = block.find(m, i)
        if k >= 0:
            j = min(j, k)
    return block[i:j].strip()


def plain(md, limit):
    t = re.sub(r"^\s*(?:[-*]|\d+\.)\s+", "", md, flags=re.M)  # drop list markers
    t = re.sub(r"[*_`#>]", "", t)
    t = re.sub(r"\s+", " ", t).strip()
    t = re.sub(r"^- ", "", t)
    return t if len(t) <= limit else t[:limit].rsplit(" ", 1)[0] + "…"


def parse_file(path):
    date = re.search(r"daily_digest_(\d{4}-\d{2}-\d{2})\.md$", path).group(1)
    text = open(path, encoding="utf-8").read()
    blocks = re.split(r"\n## \d+\. ", text)[1:]
    for b in blocks:
        head = b.split("\n", 1)[0]
        m = re.match(r"(.*?)\s*\*\((\d+) votes\)\*", head)
        title, upvotes = (m.group(1), int(m.group(2))) if m else (head.strip(), 0)
        hf = re.search(r"huggingface\.co/papers/([\w.]+)\)", b)
        if not hf:
            continue
        pid = hf.group(1)
        authors = re.search(r"\*\*Tác giả:\*\*\s*(.*)", b)
        published = re.search(r"\*\*Xuất bản lúc:\*\*\s*(\S+)", b)
        tags = re.search(r"\*\*Tag:\*\*\s*(.*)", b)
        gh = re.search(r"Github Repository \| \[(https://github\.com/[^\]]+)\]", b)

        ends = ["\n### ", "\n**Ví dụ"]
        idea_full = section(b, "### II. Main Idea", ["\n### "])
        analogy = ""
        am = re.search(r"\*\*Ví dụ[^*]*\*\*\s*(.*)", idea_full, re.S)
        if am:
            analogy = am.group(1).strip()
            idea_full = idea_full[: am.start()].strip()

        yield {
            "id": pid,
            "title": title.strip(),
            "date": date,
            "published": published.group(1) if published else date,
            "upvotes": upvotes,
            "authors": [a.strip() for a in (authors.group(1) if authors else "").split(",") if a.strip() and a.strip().lower() != "et al."],
            "raw_tags": [t.strip() for t in (tags.group(1) if tags else "").split(",") if t.strip()],
            "links": {
                "hf": f"https://huggingface.co/papers/{pid}",
                "arxiv": f"https://arxiv.org/abs/{pid}",
                "pdf": f"https://arxiv.org/pdf/{pid}",
                "github": gh.group(1) if gh else None,
            },
            "main_problem": section(b, "### I. Main Problem", ["\n### "]),
            "main_idea": idea_full,
            "analogy": analogy,
            "main_results": section(b, "### III. Main Results", ["\n### "]),
            "conclusion": section(b, "### IV. Conclusion", ["\n### "]),
        }


def main():
    global SUMMARIES, OUT
    import argparse

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--src", default=SUMMARIES, help="folder containing daily_digest_*.md (searched recursively)")
    ap.add_argument("--out", default=OUT, help="output folder for index.json, tags.json, papers/")
    args = ap.parse_args()
    SUMMARIES, OUT = os.path.abspath(args.src), os.path.abspath(args.out)

    papers = {}
    for path in sorted(glob.glob(os.path.join(SUMMARIES, "**", "daily_digest_*.md"), recursive=True)):
        for p in parse_file(path):
            # Prefer the copy inside YYYY/MM/ (newer pipeline) over root duplicates.
            if p["id"] not in papers or os.sep + "20" in os.path.relpath(path, SUMMARIES)[:5]:
                papers[p["id"]] = p

    # Tag normalisation: group raw spellings by key, display the most common one.
    spellings = defaultdict(Counter)
    for p in papers.values():
        for t in p["raw_tags"]:
            spellings[norm_key(t)][t] += 1
    display = {k: c.most_common(1)[0][0] for k, c in spellings.items()}
    counts = Counter()
    for p in papers.values():
        p["tags"] = list(dict.fromkeys(display[norm_key(t)] for t in p["raw_tags"]))
        counts.update(p["tags"])
        del p["raw_tags"]

    os.makedirs(os.path.join(OUT, "papers"), exist_ok=True)
    index = []
    for p in sorted(papers.values(), key=lambda x: (x["date"], x["upvotes"]), reverse=True):
        with open(os.path.join(OUT, "papers", f"{p['id']}.json"), "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False)
        index.append({
            "id": p["id"],
            "title": p["title"],
            "date": p["date"],
            "upvotes": p["upvotes"],
            "authors": p["authors"][:3],
            "more_authors": len(p["authors"]) > 3,
            "tags": p["tags"],
            "summary": plain(p["main_problem"], 240),
        })
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, separators=(",", ":"))

    tags = [
        {"name": display[k], "count": counts[display[k]],
         "aliases": sorted(s for s in spellings[k] if s != display[k])}
        for k in spellings
    ]
    tags.sort(key=lambda t: -t["count"])
    with open(os.path.join(OUT, "tags.json"), "w", encoding="utf-8") as f:
        json.dump(tags, f, ensure_ascii=False, separators=(",", ":"))

    raw_unique = sum(len(c) for c in spellings.values())
    print(f"papers={len(index)} raw_tag_spellings={raw_unique} canonical_tags={len(tags)}")


if __name__ == "__main__":
    main()
