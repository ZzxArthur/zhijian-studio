from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from pydantic import ValidationError

from pipeline.storage import (
    News,
    VaultInput,
    add_vault,
    connect,
    fresh_news,
    import_vault,
    list_vault,
    mark_used,
    pick_vault,
    relevance,
)


@pytest.fixture
def vault():
    with TemporaryDirectory(dir=".") as folder:
        root = Path(folder)
        with closing(connect(root / "data/vault.db")) as db:
            yield db, root


def test_seed_idempotent_and_subject_match(vault):
    db, _ = vault
    seeds = Path(__file__).parents[1] / "src/pipeline/defaults/seed.json"
    assert import_vault(db, seeds) == 10
    assert import_vault(db, seeds) == 0
    assert pick_vault(db, "磁带", ["职场"], [], 7).id == 1
    assert pick_vault(db, "", ["扫地机器人"], [], 7).category == "funny"
    assert relevance("一盒录音磁带", "当年用铅笔倒磁带", [])[0] > 0


def test_cooldown_and_last_used(vault):
    db, _ = vault
    for title in ["山路", "水路"]:
        item = VaultInput(category="quote", title=title, content=f"{title}的风景", tags=["旅行"])
        assert add_vault(db, item)
    assert not add_vault(db, VaultInput(category="funny", title="改名", content="水路 的风景"))
    assert pick_vault(db, "旅行", [], ["风景"], 7) is None
    assert pick_vault(db, "旅行", [], ["山路"], 7).id == 2
    first = pick_vault(db, "旅行", [], [], 7)
    assert first.id == 1
    assert list_vault(db)[0].used_count == 0
    mark_used(db, [], first)
    row = list_vault(db)[0]
    assert row.used_count == 1 and row.last_used_at.endswith("+08:00")
    second = pick_vault(db, "旅行", ["山路"], [], 7)
    assert second.id == 2
    mark_used(db, [], second)
    assert pick_vault(db, "旅行", ["水路"], [], 7).id == 1


def test_bulk_import_and_rollback(vault):
    db, folder = vault
    csv = folder / "notes.csv"
    csv.write_text(
        'category,title,content,tags\nquote,一,不同的内容,"风,铃"\n', encoding="utf-8-sig"
    )
    assert import_vault(db, csv) == 1
    assert list_vault(db)[0].tags == ["风", "铃"]
    md = folder / "notes.md"
    md.write_text(
        "---\ncategory: funny\ntitle: 二\ntags: [雨, 雪]\nera_or_year: 1999\n---\n雨夹雪\n\n"
        "---\ncategory: nostalgia\ntitle: 三\n---\n又一段回忆\n\n第二段\n",
        encoding="utf-8",
    )
    assert import_vault(db, md) == 2
    assert list_vault(db)[1].era_or_year == "1999"
    assert list_vault(db)[2].content == "又一段回忆\n\n第二段"
    csv.write_text("category,title,content\nquote,四,四\nother,五,五\n", encoding="utf-8")
    with pytest.raises(ValidationError):
        import_vault(db, csv)
    assert len(list_vault(db)) == 3


def test_news_seen_is_distinct_from_reported(vault):
    db, _ = vault
    news = News(title="发布会：新消息", url="https://example.org/p?a=1&b=2", source="订阅")
    via_url = News(
        title="另一标题", url="http://example.org/p/?b=2&a=1&utm_source=x#p", source="甲"
    )
    via_title = News(title="发布会 新消息", url="https://example.org/q", source="乙")
    other = News(title="另一条消息", url="https://example.org/p?a=2&b=2", source="丙")
    assert fresh_news(db, [news, via_url, via_title, other]) == [news, other]
    assert fresh_news(db, [news]) == [news]
    mark_used(db, [news], None)
    assert fresh_news(db, [news, via_url, via_title, other]) == [other]
    assert db.execute("SELECT count(*) FROM news_history").fetchone()[0] == 2
