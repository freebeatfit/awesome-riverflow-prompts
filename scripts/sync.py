#!/usr/bin/env python3
import json
import re
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
FX = "https://api.fxtwitter.com/status/"
MIN_PROMPT_LENGTH = 40
MAX_PREVIEW_BYTES = 500_000
MAX_REFS = 10
POST_PATH = re.compile(r"/([A-Za-z0-9_]{1,15})/status/([0-9]+)(?:/.*)?")
EAST_ASIAN = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")
PROMPT_HEADER = re.compile(
    r"(?im)^[ \t]*(?:\*\*)?(?:prompt(?:[ \t]+(?:below|here))?|提示[词詞]|プロンプト)"
    r"[ \t]*(?:\*\*)?(?:[👇⬇↓️：:]+[ \t]*(?:\*\*)?[ \t]*|$)"
)
PROMPT_START = re.compile(r"(?im)^(?:create|generate|edit|change|replace|restyle|transform|use (?:the|this|@)|make a)\s+")
WEB_LINK = re.compile(r"(?i)(?:https?://\S+|(?<![A-Za-z0-9_])www\.[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)")
IMAGE_REF_MARKER = re.compile(r"@Image([1-9]|10)\b")
VALID_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{1,80}")

CATEGORIES = {
    "precise-edits": ("precise-edits", "precise edits", "edits", "image-edit", "single-edit"),
    "multi-image-composition": (
        "multi-image-composition", "multi-image composition", "composition", "multi-ref", "references",
    ),
    "typography-layouts": (
        "typography-layouts", "typography & layouts", "typography", "posters", "diagrams", "menus", "labels",
    ),
    "product-branding": (
        "product-branding", "product & branding", "product", "packaging", "logos", "badges",
    ),
    "cutouts-packaging": (
        "cutouts-packaging", "cut-outs & packaging", "cut-outs", "cutouts", "transparent", "stickers",
    ),
    "editorial-portraits": (
        "editorial-portraits", "editorial & portraits", "portraits", "editorial", "fashion",
    ),
    "cinematic-scenes": ("cinematic-scenes", "cinematic scenes", "cinematic", "film-stills", "stills"),
    "landscapes-interiors": (
        "landscapes-interiors", "landscapes & interiors", "landscapes", "nature", "architecture", "interiors",
    ),
    "more": (),
}
CATEGORY_BY_SOURCE = {
    source.lower(): category
    for category, keys in CATEGORIES.items()
    for source in keys
}
LANGUAGES = {"zh": "zh-CN", "zh-cn": "zh-CN"}
RATIOS = {
    (21, 9): "21:9",
    (16, 9): "16:9",
    (3, 2): "3:2",
    (4, 3): "4:3",
    (5, 4): "5:4",
    (1, 1): "1:1",
    (4, 5): "4:5",
    (3, 4): "3:4",
    (2, 3): "2:3",
    (9, 16): "9:16",
}


@dataclass(frozen=True)
class Candidate:
    entry_id: str
    post_url: str
    creator: str
    title: str
    category: str
    prompt: str = ""
    mode: str = ""
    ref_count: int = 0
    source_type: str = "published"
    aspect_ratio: str = ""
    language: str = ""
    from_post_text: bool = False
    media_hint: str = ""
    image_url: str = ""
    model_version: str = ""
    request: dict = None
    output_assets: list = None
    input_assets: list = None


def request_bytes(url, limit=5_000_000):
    request = Request(url, headers={"User-Agent": "awesome-riverflow-prompts/1.0"})
    with urlopen(request, timeout=25) as response:
        return response.read(limit)


def read_json(url):
    return json.loads(request_bytes(url))


def post_address(url):
    if not url:
        return None
    parts = urlsplit(url)
    match = POST_PATH.fullmatch(parts.path)
    if parts.scheme == "https" and parts.hostname in {"x.com", "twitter.com", "www.x.com", "www.twitter.com"} and match:
        return match.groups()
    return None


def is_https_url(url):
    if not url:
        return False
    parts = urlsplit(url)
    return parts.scheme == "https" and bool(parts.hostname)


def media_path(url):
    return urlsplit(url).path.rsplit(".", 1)[0]


def full_prompt(text):
    return text.strip() if isinstance(text, str) and len(text.strip()) >= MIN_PROMPT_LENGTH else ""


def prompt_has_web_link(text):
    return bool(isinstance(text, str) and WEB_LINK.search(text))


def prompt_from_caption(text):
    marker = PROMPT_HEADER.search(text)
    start = PROMPT_START.search(text)
    if not marker and not start:
        return ""
    offset = marker.end() if marker else start.start()
    return full_prompt(re.sub(r"(?:\s+https://t\.co/\S+)+\s*$", "", text[offset:]))


def normalize_mode_and_refs(declared_mode, declared_refs, prompt=""):
    try:
        refs = int(declared_refs or 0)
    except (TypeError, ValueError):
        refs = 0
    refs = max(0, min(MAX_REFS, refs))
    raw_mode = (declared_mode or "").strip().lower().replace("_", "-")
    marker_count = len({int(m) for m in IMAGE_REF_MARKER.findall(prompt or "")})
    if raw_mode in {"edit", "image-edit", "composition"} or refs > 0 or marker_count > 0:
        effective_refs = max(refs, marker_count, 1)
        return "edit", min(MAX_REFS, effective_refs)
    return "text-to-image", 0


def prompt_aspect_ratio(declared, photo=None):
    if declared and re.fullmatch(r"[0-9]+:[0-9]+", declared.strip()):
        return declared.strip()
    if photo:
        width, height = photo.get("width"), photo.get("height")
        if width and height:
            nearest = min(RATIOS, key=lambda ratio: abs(width / height - ratio[0] / ratio[1]))
            if abs(width / height - nearest[0] / nearest[1]) < 0.07:
                return RATIOS[nearest]
    return "1:1"


def read_jsonl_rows(rows):
    for row in rows:
        post_url = row.get("postUrl") or row.get("post_url") or ""
        creator = (row.get("creator") or "").removeprefix("@")
        address = post_address(post_url)
        raw_id = (row.get("id") or "").strip()
        if not raw_id and address:
            raw_id = f"x-{address[1]}"
        source_type = (row.get("source_type") or row.get("sourceType") or "published").strip().lower()
        if source_type not in {"published", "original"}:
            source_type = "published"
        try:
            ref_count = int(row.get("ref_count") or row.get("refCount") or 0)
        except (TypeError, ValueError):
            ref_count = 0
        yield Candidate(
            entry_id=raw_id,
            post_url=post_url,
            creator=creator,
            title=row.get("title") or "",
            category=row.get("category") or "",
            prompt=full_prompt(row.get("prompt") or ""),
            mode=row.get("mode") or "",
            ref_count=ref_count,
            source_type=source_type,
            aspect_ratio=row.get("aspectRatio") or row.get("aspect_ratio") or "",
            language=row.get("language") or "",
            from_post_text=bool(row.get("from_post_text")),
            media_hint=row.get("media_hint") or "",
            image_url=row.get("image_url") or row.get("imageUrl") or "",
            model_version=row.get("model_version") or row.get("modelVersion") or "",
            request=row.get("request"),
            output_assets=row.get("output_assets") or [],
            input_assets=row.get("input_assets") or [],
        )


def read_local_jsonl(path):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return list(read_jsonl_rows(rows))


# Public upstream JSON sources can be appended here as community Riverflow lists launch.
SOURCES = ()


def discover(sources, local_jsonl=None):
    candidates = []
    loaded = 0
    if local_jsonl is not None and local_jsonl.exists():
        found = read_local_jsonl(local_jsonl)
        loaded += 1
        candidates.extend(found)
        print(f"Source loaded {local_jsonl.name}: {len(found)} candidates", flush=True)
    for url, read in sources:
        try:
            rows = read_json(url)
            if not isinstance(rows, list):
                raise ValueError("expected a JSON list")
            found = list(read(rows))
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Source skipped {url}: {error}", flush=True)
            continue
        loaded += 1
        candidates.extend(found)
        print(f"Source loaded {url}: {len(rows)} rows, {len(found)} candidates", flush=True)
    return loaded, candidates


def group_candidates(candidates):
    grouped = defaultdict(list)
    invalid = 0
    for candidate in candidates:
        if candidate.source_type == "original":
            if not VALID_ID.fullmatch(candidate.entry_id):
                invalid += 1
                continue
            grouped[candidate.entry_id].append(candidate)
            continue
        address = post_address(candidate.post_url)
        if address:
            if address[0].lower() != candidate.creator.lower():
                invalid += 1
                continue
            entry_id = candidate.entry_id if VALID_ID.fullmatch(candidate.entry_id) else f"x-{address[1]}"
            grouped[entry_id].append(candidate)
            continue
        if is_https_url(candidate.post_url) and candidate.creator.strip() and VALID_ID.fullmatch(candidate.entry_id):
            grouped[candidate.entry_id].append(candidate)
        else:
            invalid += 1
    return grouped, invalid


def verify_post(post_id):
    try:
        result = read_json(FX + post_id)
    except HTTPError as error:
        if error.code in {404, 410}:
            return {"status": "missing post"}
        raise
    if result.get("code") in {404, 410}:
        return {"status": "missing post"}
    tweet = result["tweet"]
    if str(tweet["id"]) != post_id:
        raise ValueError(f"FxTwitter returned a different post for {post_id}")
    photos = []
    for photo in (tweet.get("media") or {}).get("photos", []):
        url = urlsplit(photo.get("url") or "")
        if (url.scheme, url.hostname) != ("https", "pbs.twimg.com"):
            continue
        photos.append({
            "url": photo["url"],
            "width": photo.get("width"),
            "height": photo.get("height"),
        })
    return {
        "status": "found",
        "creator": tweet["author"]["screen_name"],
        "photos": photos,
        "language": tweet.get("lang") or "und",
        "prompt": prompt_from_caption(tweet["text"]),
        "likes": tweet.get("likes") or 0,
    }


def download_preview(image_url):
    parts = urlsplit(image_url)
    path = media_path(image_url)
    for size in ("medium", "small", "360x360"):
        url = urlunsplit((parts.scheme, parts.netloc, path, urlencode({"format": "jpg", "name": size}), ""))
        try:
            image = request_bytes(url, MAX_PREVIEW_BYTES)
        except HTTPError as error:
            if error.code != 404:
                raise
            continue
        if len(image) < MAX_PREVIEW_BYTES and image.startswith(b"\xff\xd8") and image.endswith(b"\xff\xd9"):
            return image
    return None


def prompt_language(prompt, declared, post_language):
    if declared:
        return LANGUAGES.get(declared.lower(), declared)
    east_asian = EAST_ASIAN.findall(prompt)
    if len(east_asian) >= sum(c.isascii() and c.isalpha() for c in prompt) / 3 and east_asian:
        return "ja" if re.search(r"[\u3040-\u30ff]", prompt) else "zh-CN"
    normalized = LANGUAGES.get(post_language.lower(), post_language)
    return normalized if normalized not in {"zh-CN", "ja", "und", "qme", "zxx"} else "en"


def prompt_category(candidates):
    mapped = [
        CATEGORY_BY_SOURCE[entry.category.strip().lower()]
        for entry in candidates
        if entry.category and entry.category.strip().lower() in CATEGORY_BY_SOURCE
    ]
    return mapped[0] if mapped else "more"


def choose_entry(entry_id, candidates, verified, titles, added, local_preview=False):
    primary = candidates[0]
    source_type = primary.source_type

    if source_type == "original":
        matched = candidates
        creator = primary.creator.strip() or "Freebeat"
        post_url = ""
        preview = ""
        photo = None
        verified_prompt = ""
        verified_lang = "en"
        likes = 0
        image_url = ""
    elif local_preview:
        matched = candidates
        creator = primary.creator.strip()
        post_url = primary.post_url
        preview = f"previews/{entry_id}.jpg"
        photo = None
        verified_prompt = ""
        verified_lang = "en"
        likes = 0
        image_url = next((entry.image_url for entry in matched if entry.image_url), "")
    else:
        if not verified or verified.get("status") != "found":
            return (verified or {}).get("status", "missing post"), None
        creator = verified["creator"]
        matched = [entry for entry in candidates if entry.creator.lower() == creator.lower()]
        if not matched:
            return "author mismatch", None
        photos = verified.get("photos") or []
        if not photos:
            return "no creator image", None
        selected_hint = next((entry.media_hint for entry in matched if entry.media_hint), "")
        if selected_hint:
            photo = next((p for p in photos if media_path(p["url"]) == media_path(selected_hint)), None)
            if photo is None:
                return "prompt and creator image differ", None
        else:
            photo = photos[0]
        address = post_address(matched[0].post_url)
        post_id = address[1] if address else entry_id.removeprefix("x-")
        post_url = f"https://x.com/{creator}/status/{post_id}"
        preview = f"previews/{entry_id}.jpg"
        verified_prompt = verified.get("prompt", "")
        verified_lang = verified.get("language") or "und"
        likes = verified.get("likes") or 0
        image_url = photo["url"]

    selected = next((entry for entry in matched if entry.prompt), None)
    prompt = selected.prompt if selected else verified_prompt
    if not prompt:
        return "no full prompt", None
    if any(prompt_has_web_link(text) for text in (verified_prompt, *(entry.prompt for entry in matched))):
        return "prompt contains web link", None
    lookup_key = entry_id.removeprefix("x-")
    title = titles.get(entry_id) or titles.get(lookup_key) or next(
        (entry.title.strip() for entry in matched if entry.title.strip() and not EAST_ASIAN.search(entry.title)),
        "",
    )
    if not title:
        return "no English title", None

    declared_mode = next((entry.mode for entry in matched if entry.mode), "")
    declared_refs = max((entry.ref_count for entry in matched), default=0)
    mode, ref_count = normalize_mode_and_refs(declared_mode, declared_refs, prompt)
    declared_ratio = next((entry.aspect_ratio for entry in matched if entry.aspect_ratio), "")

    record = {
        "id": entry_id,
        "title": title,
        "category": prompt_category(matched),
        "mode": mode,
        "ref_count": ref_count,
        "source_type": source_type,
        "model_version": next((entry.model_version for entry in matched if entry.model_version), ""),
        "aspect_ratio": prompt_aspect_ratio(declared_ratio, photo),
        "language": prompt_language(prompt, selected.language if selected else "", verified_lang),
        "prompt": prompt,
        "creator": creator,
        "post_url": post_url,
        "preview": preview,
        "date_added": added,
        "likes": likes,
    }
    if image_url:
        record["image_url"] = image_url
    selected_source = next((entry for entry in matched if entry.request), None)
    if selected_source:
        record["request"] = selected_source.request
        record["output_assets"] = selected_source.output_assets or []
        record["input_assets"] = selected_source.input_assets or []
    return "ready", record


def read_local(path, empty):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else empty


def write_if_changed(path, content):
    if path.exists() and path.read_bytes() == content:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as staged:
        temp = Path(staged.name)
        try:
            staged.write(content)
            staged.close()
            temp.chmod(0o644)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def sync(root=ROOT, sources=None):
    data = root / "data"
    local_jsonl = data / "prompts.jsonl" if sources is None else None
    loaded, candidates = discover(SOURCES if sources is None else sources, local_jsonl=local_jsonl)
    if not loaded:
        print("No source loaded. No files changed.")
        return 1

    existing = read_local(data / "prompts.json", [])
    verification = read_local(data / "verification.json", {})
    titles = read_local(data / "english-titles.json", {})
    published_ids = {entry["id"] for entry in existing}
    published_x_ids = {
        addr[1]
        for entry in existing
        if (addr := post_address(entry.get("post_url", ""))) is not None
    }
    grouped, invalid = group_candidates(candidates)
    duplicates = len(candidates) - invalid - len(grouped)
    results = Counter()
    if invalid:
        results["invalid URL, creator, or ID"] = invalid

    pending_local = {}
    pending_remote = {}
    for entry_id, group in sorted(grouped.items()):
        x_addr = post_address(group[0].post_url)
        if entry_id in published_ids or (x_addr and x_addr[1] in published_x_ids):
            results["already published"] += 1
        elif group[0].source_type == "original":
            if any(entry.prompt for entry in group):
                pending_local[entry_id] = group
            else:
                results["no full prompt"] += 1
        elif not any(entry.prompt or entry.from_post_text for entry in group):
            results["no full prompt"] += 1
        elif (root / "previews" / f"{entry_id}.jpg").exists() and any(entry.prompt for entry in group):
            pending_local[entry_id] = group
        elif x_addr:
            pending_remote[x_addr[1]] = (entry_id, group)
        else:
            results["missing local preview"] += 1

    unchecked = [post_id for post_id in pending_remote if post_id not in verification]
    added = datetime.now(timezone.utc).date().isoformat()
    new_entries = []
    new_previews = {}

    for entry_id, group in pending_local.items():
        status, entry = choose_entry(entry_id, group, None, titles, added, local_preview=True)
        if entry:
            new_entries.append(entry)
        else:
            results[status] += 1

    if pending_remote:
        try:
            with ThreadPoolExecutor(max_workers=8) as pool:
                for post_id, result in zip(unchecked, pool.map(verify_post, unchecked)):
                    verification[post_id] = result
                ready = {}
                for post_id, (entry_id, group) in pending_remote.items():
                    status, entry = choose_entry(entry_id, group, verification[post_id], titles, added)
                    if entry:
                        ready[post_id] = entry
                    else:
                        results[status] += 1
                image_urls = (entry["image_url"] for entry in ready.values())
                for entry, preview in zip(ready.values(), pool.map(download_preview, image_urls)):
                    if preview:
                        new_entries.append(entry)
                        new_previews[entry["id"]] = preview
                    else:
                        results["no preview under 500 KB"] += 1
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(f"Verification stopped: {error}. No files changed.", flush=True)
            return 1

    entries = existing + new_entries
    for entry in entries:
        write_if_changed(data / "prompts" / f"{entry['id']}.txt", entry["prompt"].encode("utf-8"))
    for entry_id, preview in new_previews.items():
        write_if_changed(root / "previews" / f"{entry_id}.jpg", preview)
    if verification:
        write_if_changed(data / "verification.json", json_bytes(verification))
    write_if_changed(data / "prompts.json", json_bytes(entries))

    published_count = sum(1 for e in entries if e.get("source_type") != "original")
    original_count = len(entries) - published_count
    print(f"{len(candidates)} candidates; {len(grouped)} unique entries; {duplicates} duplicates")
    print(f"Local entries: {len(pending_local)}; FxTwitter checks: {len(unchecked)} new, {len(pending_remote) - len(unchecked)} cached")
    print(f"Total: {len(entries)} ({published_count} published, {original_count} Freebeat originals); {len(new_entries)} new")
    for reason, count in sorted(results.items()):
        print(f"{reason}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(sync())
