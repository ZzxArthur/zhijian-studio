"""写实照片风格库：本地照片管理、按主题智能匹配与 Openverse 免版权实拍扩充。"""

import base64
import hashlib
import json
import mimetypes
import re
from datetime import datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

import httpx

from .storage import TZ

PhotoCategory = Literal[
    "city_night",
    "cafe_desk",
    "nostalgia",
    "workplace",
    "nature_calm",
    "life_daily",
]

CATEGORY_LABELS: dict[str, str] = {
    "city_night": "城市夜景",
    "cafe_desk": "咖啡书桌",
    "nostalgia": "怀旧胶片",
    "workplace": "职场通勤",
    "nature_calm": "自然治愈",
    "life_daily": "人间烟火",
}

CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "city_night": (
        "夜",
        "深夜",
        "城市",
        "地铁",
        "街头",
        "便利店",
        "熬夜",
        "失眠",
        "霓虹",
        "下班",
        "路灯",
        "凌晨",
    ),
    "cafe_desk": (
        "咖啡",
        "读书",
        "书",
        "学习",
        "笔记",
        "写作",
        "效率",
        "思考",
        "考试",
        "四级",
        "翻译",
        "桌",
    ),
    "nostalgia": (
        "小时候",
        "童年",
        "怀旧",
        "老",
        "胶片",
        "磁带",
        "照片",
        "回忆",
        "过去",
        "以前",
        "旧",
        "火车",
        "同学",
    ),
    "workplace": (
        "职场",
        "工作",
        "加班",
        "老板",
        "同事",
        "工资",
        "开会",
        "裁员",
        "电脑",
        "AI",
        "办公",
        "通勤",
        "辞职",
        "打工人",
    ),
    "nature_calm": (
        "海",
        "山",
        "雨",
        "风",
        "落日",
        "旅行",
        "假期",
        "放假",
        "散步",
        "树",
        "天",
        "流星",
        "自然",
        "自由",
    ),
    "life_daily": (
        "吃",
        "饭",
        "买",
        "家",
        "朋友",
        "恋爱",
        "前任",
        "生活",
        "消费",
        "省钱",
        "猫",
        "狗",
        "租房",
        "日常",
        "婚",
    ),
}

PHOTO_STYLES = frozenset(
    {
        "photo_film",
        "photo_polaroid",
        "photo_magazine",
        "photo_mood",
        "photo_split",
        "photo_headline",
    }
)

ALLOWED_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp"}

# 精选免版权高清实拍种子（Unsplash/Pexels 公开 CDN），用于一键初始化本地照片库。
STARTER_SEEDS: list[tuple[PhotoCategory, str, str, list[str]]] = [
    # city_night
    ("city_night", "东京夜雨街角", "https://images.unsplash.com/photo-1519681393784-d120267933ba?auto=format&fit=crop&w=1080&q=82", ["夜空", "星光", "深夜"]),
    ("city_night", "都市夜色灯火", "https://images.unsplash.com/photo-1519501025264-65ba15a82390?auto=format&fit=crop&w=1080&q=82", ["城市", "夜景", "建筑"]),
    ("city_night", "霓虹街头漫步", "https://images.unsplash.com/photo-1503899036084-c55cdd92da26?auto=format&fit=crop&w=1080&q=82", ["街头", "霓虹", "夜归"]),
    ("city_night", "夜班地铁站台", "https://images.unsplash.com/photo-1477959858617-67f85cf4f1df?auto=format&fit=crop&w=1080&q=82", ["天际线", "都市", "黄昏"]),
    ("city_night", "深夜街巷微光", "https://images.unsplash.com/photo-1514565131-fce0801e5785?auto=format&fit=crop&w=1080&q=82", ["深夜", "街道", "灯火"]),
    ("city_night", "雨夜车灯倒影", "https://images.unsplash.com/photo-1480714378408-67cf0d13bc1b?auto=format&fit=crop&w=1080&q=82", ["城市", "写字楼", "通勤"]),
    # cafe_desk
    ("cafe_desk", "午后手冲咖啡", "https://images.unsplash.com/photo-1495474472287-4d71bcdd2085?auto=format&fit=crop&w=1080&q=82", ["咖啡", "午后", "桌边"]),
    ("cafe_desk", "窗边咖啡与书", "https://images.unsplash.com/photo-1501339847302-ac426a4a7cbb?auto=format&fit=crop&w=1080&q=82", ["咖啡馆", "温暖", "日常"]),
    ("cafe_desk", "书桌笔记本光影", "https://images.unsplash.com/photo-1455390582262-044cdead277a?auto=format&fit=crop&w=1080&q=82", ["写作", "笔记本", "思考"]),
    ("cafe_desk", "旧书页与晨光", "https://images.unsplash.com/photo-1512820790803-83ca734da794?auto=format&fit=crop&w=1080&q=82", ["阅读", "书本", "安静"]),
    ("cafe_desk", "书店木架角落", "https://images.unsplash.com/photo-1507842217343-583bb7270b66?auto=format&fit=crop&w=1080&q=82", ["书店", "图书馆", "知识"]),
    ("cafe_desk", "极简木桌台灯", "https://images.unsplash.com/photo-1434030216411-0b793f4b4173?auto=format&fit=crop&w=1080&q=82", ["学习", "考试", "笔记"]),
    # nostalgia
    ("nostalgia", "落日老街电车", "https://images.unsplash.com/photo-1493976040374-85c8e12f0c0e?auto=format&fit=crop&w=1080&q=82", ["老街", "夕阳", "怀旧"]),
    ("nostalgia", "复古胶片相机", "https://images.unsplash.com/photo-1495121553079-4c61bcce1894?auto=format&fit=crop&w=1080&q=82", ["胶片", "摄影", "旧物"]),
    ("nostalgia", "午后旧巷光影", "https://images.unsplash.com/photo-1476514525535-07fb3b4ae5f1?auto=format&fit=crop&w=1080&q=82", ["远行", "列车", "回忆"]),
    ("nostalgia", "复古唱片机", "https://images.unsplash.com/photo-1461360228754-6e81c478b882?auto=format&fit=crop&w=1080&q=82", ["音乐", "唱片", "童年"]),
    ("nostalgia", "老式书信明信片", "https://images.unsplash.com/photo-1516979187457-637abb4f9353?auto=format&fit=crop&w=1080&q=82", ["旧书", "校园", "青春"]),
    ("nostalgia", "黄昏绿皮站台", "https://images.unsplash.com/photo-1474487548417-781cb71495f3?auto=format&fit=crop&w=1080&q=82", ["火车", "站台", "远方"]),
    # workplace
    ("workplace", "极简办公桌面", "https://images.unsplash.com/photo-1497215842964-222b430dc094?auto=format&fit=crop&w=1080&q=82", ["职场", "办公室", "桌面"]),
    ("workplace", "深夜加班屏幕光", "https://images.unsplash.com/photo-1498050108023-c5249f4df085?auto=format&fit=crop&w=1080&q=82", ["电脑", "加班", "打工人"]),
    ("workplace", "开放式团队讨论", "https://images.pexels.com/photos/3184291/pexels-photo-3184291.jpeg?auto=compress&cs=tinysrgb&w=1080", ["团队", "会议", "协作"]),
    ("workplace", "写字楼玻璃幕墙", "https://images.unsplash.com/photo-1486406146926-c627a92ad1ab?auto=format&fit=crop&w=1080&q=82", ["写字楼", "通勤", "都市"]),
    ("workplace", "咖啡与笔记本办公", "https://images.unsplash.com/photo-1499750310107-5fef28a66643?auto=format&fit=crop&w=1080&q=82", ["远程办公", "思考", "职场"]),
    ("workplace", "通勤地铁窗外", "https://images.unsplash.com/photo-1522202176988-66273c2fd55f?auto=format&fit=crop&w=1080&q=82", ["职场", "交流", "日常"]),
    # nature_calm
    ("nature_calm", "海岸日落余晖", "https://images.unsplash.com/photo-1507525428034-b723cf961d3e?auto=format&fit=crop&w=1080&q=82", ["海边", "落日", "治愈"]),
    ("nature_calm", "晨雾山谷松林", "https://images.unsplash.com/photo-1506744038136-46273834b3fb?auto=format&fit=crop&w=1080&q=82", ["山川", "自然", "放假"]),
    ("nature_calm", "雨滴车窗朦胧", "https://images.unsplash.com/photo-1515694346937-94d85e41e6f0?auto=format&fit=crop&w=1080&q=82", ["雨天", "情绪", "安静"]),
    ("nature_calm", "林间阳光树影", "https://images.unsplash.com/photo-1441974231531-c6227db76b6a?auto=format&fit=crop&w=1080&q=82", ["森林", "散步", "阳光"]),
    ("nature_calm", "晚霞云海公路", "https://images.unsplash.com/photo-1470071459604-3b5ec3a7fe05?auto=format&fit=crop&w=1080&q=82", ["晚霞", "远方", "自由"]),
    ("nature_calm", "湖面微风静谧", "https://images.unsplash.com/photo-1501785888041-af3ef285b470?auto=format&fit=crop&w=1080&q=82", ["旅行", "风景", "治愈"]),
    # life_daily
    ("life_daily", "温暖家常餐桌", "https://images.unsplash.com/photo-1504674900247-0877df9cc836?auto=format&fit=crop&w=1080&q=82", ["美食", "餐桌", "烟火气"]),
    ("life_daily", "窗台晒太阳的猫", "https://images.unsplash.com/photo-1514888286974-6c03e2ca1dba?auto=format&fit=crop&w=1080&q=82", ["猫咪", "居家", "治愈"]),
    ("life_daily", "街角烘焙小店", "https://images.unsplash.com/photo-1509440159596-0249088772ff?auto=format&fit=crop&w=1080&q=82", ["面包", "早餐", "日常"]),
    ("life_daily", "黄昏街头行人", "https://images.unsplash.com/photo-1517457373958-b7bdd4587205?auto=format&fit=crop&w=1080&q=82", ["朋友", "聚会", "欢笑"]),
    ("life_daily", "清晨花市一角", "https://images.unsplash.com/photo-1490750967868-88aa4486c946?auto=format&fit=crop&w=1080&q=82", ["鲜花", "生活", "礼物"]),
    ("life_daily", "深夜拉面热气", "https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=1080&q=82", ["夜宵", "吃饭", "生活"]),
]

FALLBACK_DATA_URI = (
    "data:image/svg+xml;base64,"
    + base64.b64encode(
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1440">'
        b'<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">'
        b'<stop offset="0%" stop-color="#2c3539"/><stop offset="55%" stop-color="#4a3f35"/>'
        b'<stop offset="100%" stop-color="#1c1f24"/></linearGradient></defs>'
        b'<rect width="1080" height="1440" fill="url(#g)"/></svg>'
    ).decode("ascii")
)


def photos_root(base: Path | None = None) -> Path:
    return (base or Path("data/photos")).resolve()


def _manifest_path(root: Path) -> Path:
    return root / "manifest.json"


def _load_manifest(root: Path) -> list[dict]:
    path = _manifest_path(root)
    if not path.is_file():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save_manifest(root: Path, items: list[dict]) -> None:
    root.mkdir(parents=True, exist_ok=True)
    _manifest_path(root).write_text(
        json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8"
    )


def sync_manifest(root: Path | None = None) -> list[dict]:
    """同步 manifest.json 与磁盘文件：清理失效条目，自动收录手动放入目录的新照片。"""
    base = photos_root(root)
    if not base.exists():
        return []
    existing = _load_manifest(base)
    valid: list[dict] = []
    seen_rel: set[str] = set()
    dirty = False
    for entry in existing:
        rel = entry.get("rel_path", "")
        full = base / rel
        if rel and full.is_file() and full.suffix.lower() in ALLOWED_SUFFIXES:
            valid.append(entry)
            seen_rel.add(rel)
        else:
            dirty = True
    for file in sorted(base.rglob("*")):
        if not file.is_file() or file.suffix.lower() not in ALLOWED_SUFFIXES:
            continue
        rel = file.relative_to(base).as_posix()
        if rel in seen_rel:
            continue
        parent = file.parent.name
        category = parent if parent in CATEGORY_LABELS else "life_daily"
        valid.append(
            {
                "id": hashlib.sha1(rel.encode()).hexdigest()[:12],
                "rel_path": rel,
                "category": category,
                "title": file.stem[:40],
                "tags": [CATEGORY_LABELS[category]],
                "source": "local",
                "source_url": "",
                "created_at": datetime.now(TZ).isoformat(timespec="seconds"),
            }
        )
        seen_rel.add(rel)
        dirty = True
    if dirty:
        _save_manifest(base, valid)
    return valid


def list_photos(
    category: str | None = None,
    q: str = "",
    root: Path | None = None,
) -> dict:
    items = sync_manifest(root)
    counts = {key: 0 for key in CATEGORY_LABELS}
    for it in items:
        cat = it.get("category", "life_daily")
        if cat in counts:
            counts[cat] += 1
    filtered = items
    if category and category in CATEGORY_LABELS:
        filtered = [it for it in filtered if it.get("category") == category]
    query = q.strip().casefold()
    if query:
        filtered = [
            it
            for it in filtered
            if query in it.get("title", "").casefold()
            or any(query in t.casefold() for t in it.get("tags", []))
            or query in CATEGORY_LABELS.get(it.get("category", ""), "").casefold()
        ]
    # 最新的排前面
    filtered = list(reversed(filtered))
    return {
        "total": len(items),
        "counts": counts,
        "categories": [{"id": k, "label": v, "count": counts[k]} for k, v in CATEGORY_LABELS.items()],
        "items": [
            {
                **it,
                "category_label": CATEGORY_LABELS.get(it.get("category", ""), "生活"),
                "url": f"/photos/{it['rel_path']}",
            }
            for it in filtered
        ],
    }


def _detect_ext(content: bytes, filename: str = "") -> str:
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp"
    ext = Path(filename).suffix.lower()
    if ext in ALLOWED_SUFFIXES:
        return ext
    raise ValueError("仅支持 JPG、PNG 或 WebP 图片文件")


def save_photo_bytes(
    content: bytes,
    category: PhotoCategory,
    *,
    filename: str = "photo.jpg",
    title: str = "",
    tags: list[str] | None = None,
    source: str = "upload",
    source_url: str = "",
    root: Path | None = None,
) -> dict:
    if len(content) < 512:
        raise ValueError("图片文件过小或已损坏")
    if len(content) > 15 * 1024 * 1024:
        raise ValueError("单张图片不能超过 15MB")
    ext = _detect_ext(content, filename)
    base = photos_root(root)
    folder = base / category
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha1(content).hexdigest()[:12]
    items = sync_manifest(base)
    for item in items:
        if item["id"] == digest or (source_url and item.get("source_url") == source_url):
            return {
                **item,
                "category_label": CATEGORY_LABELS[item["category"]],
                "url": f"/photos/{item['rel_path']}",
                "duplicate": True,
            }
    safe_name = f"{digest}{ext}"
    rel_path = f"{category}/{safe_name}"
    (base / rel_path).write_bytes(content)
    clean_title = (title or Path(filename).stem or CATEGORY_LABELS[category]).strip()[:40]
    clean_tags = [t.strip() for t in (tags or [CATEGORY_LABELS[category]]) if t.strip()][:8]
    entry = {
        "id": digest,
        "rel_path": rel_path,
        "category": category,
        "title": clean_title,
        "tags": clean_tags,
        "source": source,
        "source_url": source_url,
        "created_at": datetime.now(TZ).isoformat(timespec="seconds"),
    }
    items.append(entry)
    _save_manifest(base, items)
    return {
        **entry,
        "category_label": CATEGORY_LABELS[category],
        "url": f"/photos/{rel_path}",
        "duplicate": False,
    }


def delete_photo(photo_id: str, root: Path | None = None) -> bool:
    base = photos_root(root)
    items = sync_manifest(base)
    kept = []
    removed = False
    for it in items:
        if it["id"] == photo_id:
            target = base / it["rel_path"]
            if target.is_file():
                target.unlink()
            removed = True
        else:
            kept.append(it)
    if removed:
        _save_manifest(base, kept)
    return removed


def fetch_openverse_photos(
    query: str,
    category: PhotoCategory,
    count: int = 8,
    root: Path | None = None,
) -> dict:
    """从 Openverse 免费免版权实拍图库按关键词批量拉取照片到本地风格库。"""
    clean_query = query.strip()
    if not clean_query:
        raise ValueError("请输入搜索关键词（推荐英文效果更好，如 night street / coffee shop / sunset sea）")
    count = max(1, min(count, 20))
    base = photos_root(root)
    added: list[dict] = []
    skipped = 0
    with httpx.Client(
        timeout=15,
        follow_redirects=True,
        headers={"User-Agent": "ZhijianEditorialStudio/1.0"},
    ) as client:
        resp = client.get(
            "https://api.openverse.org/v1/images/",
            params={
                "q": clean_query,
                "page_size": min(count * 3, 40),
                "license_type": "commercial",
                "category": "photograph",
            },
        )
        resp.raise_for_status()
        results = resp.json().get("results", [])
        for row in results:
            if len(added) >= count:
                break
            url = row.get("url") or row.get("thumbnail")
            if not url:
                continue
            width = row.get("width") or 0
            if width and width < 600:
                continue
            try:
                img = client.get(url, timeout=12)
                img.raise_for_status()
                ctype = (img.headers.get("content-type") or "").lower()
                if "image/" not in ctype:
                    continue
                saved = save_photo_bytes(
                    img.content,
                    category,
                    filename=f"ov_{uuid4().hex[:8]}.jpg",
                    title=(row.get("title") or clean_query)[:40],
                    tags=[CATEGORY_LABELS[category], clean_query[:16]],
                    source="openverse",
                    source_url=url,
                    root=base,
                )
                if saved.get("duplicate"):
                    skipped += 1
                else:
                    added.append(saved)
            except (httpx.HTTPError, ValueError, OSError):
                continue
    return {"added": len(added), "skipped": skipped, "items": added}


def seed_starter_photos(root: Path | None = None) -> dict:
    """下载内置的 36 张精选写实摄影种子图到本地 data/photos/。"""
    base = photos_root(root)
    added = 0
    skipped = 0
    failed = 0
    with httpx.Client(
        timeout=15,
        follow_redirects=True,
        headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36"},
    ) as client:
        for category, title, url, tags in STARTER_SEEDS:
            try:
                r = client.get(url)
                r.raise_for_status()
                saved = save_photo_bytes(
                    r.content,
                    category,
                    filename=f"{category}_{title}.jpg",
                    title=title,
                    tags=tags,
                    source="starter",
                    source_url=url,
                    root=base,
                )
                if saved.get("duplicate"):
                    skipped += 1
                else:
                    added += 1
            except (httpx.HTTPError, ValueError, OSError):
                failed += 1
    return {"added": added, "skipped": skipped, "failed": failed}


def _file_to_data_uri(path: Path) -> str:
    mime = mimetypes.guess_type(path.name)[0] or "image/jpeg"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _best_category(text: str) -> PhotoCategory:
    low = text.casefold()
    best_cat: PhotoCategory = "life_daily"
    best_score = 0
    for cat, words in CATEGORY_KEYWORDS.items():
        score = sum(1 for w in words if w.casefold() in low)
        if score > best_score:
            best_score = score
            best_cat = cat  # type: ignore[assignment]
    if best_score == 0:
        # 稳定按文本哈希选一个风格类目，避免每次全落到同一个分类
        cats = tuple(CATEGORY_LABELS)
        idx = int(hashlib.md5(low.encode("utf-8")).hexdigest(), 16) % len(cats)
        return cats[idx]  # type: ignore[return-value]
    return best_cat


def pick_photo_uris_for_cards(
    cards: list,
    *,
    photo_id: str | None = None,
    root: Path | None = None,
) -> list[str]:
    """为一组卡片智能匹配不重复的本地实拍照片 data URI。"""
    base = photos_root(root)
    items = sync_manifest(base)
    if not items:
        return [FALLBACK_DATA_URI for _ in cards]

    by_id = {it["id"]: it for it in items}
    if photo_id and photo_id in by_id:
        chosen = _file_to_data_uri(base / by_id[photo_id]["rel_path"])
        return [chosen for _ in cards]

    # 根据整组卡片文案确定主氛围分类，再按稳定顺序挑选不重复照片
    joined = " ".join(
        f"{getattr(c, 'title', '')} {getattr(c, 'body', '')}"
        if not isinstance(c, dict)
        else f"{c.get('title', '')} {c.get('body', '')}"
        for c in cards
    )
    primary_cat = _best_category(joined)
    primary_pool = [it for it in items if it.get("category") == primary_cat]
    rest_pool = [it for it in items if it.get("category") != primary_cat]

    # 稳定伪随机偏移，让不同主题拿到不同实拍图
    seed_val = int(hashlib.md5(joined.encode("utf-8")).hexdigest()[:8], 16)
    if primary_pool:
        offset = seed_val % len(primary_pool)
        primary_pool = primary_pool[offset:] + primary_pool[:offset]
    if rest_pool:
        offset2 = seed_val % len(rest_pool)
        rest_pool = rest_pool[offset2:] + rest_pool[:offset2]
    ordered = primary_pool + rest_pool

    uris: list[str] = []
    for idx in range(len(cards)):
        pick = ordered[idx % len(ordered)]
        uris.append(_file_to_data_uri(base / pick["rel_path"]))
    return uris


def pick_single_photo_uri(
    text: str,
    *,
    photo_id: str | None = None,
    root: Path | None = None,
) -> str:
    return pick_photo_uris_for_cards([{"title": text, "body": ""}], photo_id=photo_id, root=root)[0]
