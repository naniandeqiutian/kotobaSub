from __future__ import annotations

from app.subtitles import (
    Subtitle,
    format_srt,
    normalize_segments,
    srt_timestamp,
    write_srt,
)


def test_timestamp():
    assert srt_timestamp(0) == "00:00:00,000"
    assert srt_timestamp(1.2345) == "00:00:01,234"
    assert srt_timestamp(3661.2) == "01:01:01,200"


def test_split_long_segment_preserves_time_range():
    seg = Subtitle(1.0, 10.0, "今日はとても良い天気ですね。散歩に行きましょう。公園で友達に会いました。")
    out = normalize_segments([seg], max_chars=18)
    assert len(out) >= 2
    assert out[0].start >= 1.0
    assert out[-1].end <= 10.01
    for prev, nxt in zip(out, out[1:]):
        assert nxt.start >= prev.end - 0.001
    assert "".join(x.text for x in out).replace(" ", "") != ""


def test_format_bilingual():
    segs = [Subtitle(0, 1.5, "こんにちは。"), Subtitle(1.6, 3.0, "いい天気ですね。")]
    text = format_srt(segs, ["你好。", "天气真好。"], bilingual=True)
    assert "1\n00:00:00,000 --> 00:00:01,500\nこんにちは。\n你好。" in text
    assert "2\n00:00:01,600 --> 00:00:03,000" in text


def test_split_does_not_break_katakana_word():
    seg = Subtitle(0.0, 20.0, "あしらったゼザインのパック牛乳である森永のおいしい牛乳は濃い青色に牛乳瓶をあしらった")
    out = normalize_segments([seg], max_chars=16, max_duration=5)
    assert len(out) >= 3
    assert all(not (line.text.endswith("パ") or line.text.startswith("ック")) for line in out)


def test_english_wrap_keeps_words():
    seg = Subtitle(0.0, 10.0, "This is a long English sentence that should be wrapped into several readable subtitle lines without cutting any word in half.")
    out = normalize_segments([seg], language="en")
    assert len(out) >= 2
    for line in out:
        assert "hal" not in line.text or "half" in line.text
        for word in line.text.split():
            assert word in seg.text.split()
    assert " ".join(line.text for line in out).split() == seg.text.split()


def test_mixed_multiline_srt(tmp_path):
    segs = [Subtitle(0, 1.5, "こんにちは。"), Subtitle(1.6, 3.0, "いい天気ですね。")]
    from app.subtitles import write_mixed_srt

    path = write_mixed_srt(
        tmp_path / "mixed.srt",
        segs,
        [["你好。", "天气真好。"], ["Hello.", "Nice weather."]],
    )
    text = path.read_text(encoding="utf-8-sig")
    assert "こんにちは。" not in text
    assert "你好。\nHello." in text
    assert "天气真好。\nNice weather." in text
    assert "1\n00:00:00,000 --> 00:00:01,500" in text


def test_write_srt_utf8_sig(tmp_path):
    path = write_srt(tmp_path / "a.ja.srt", [Subtitle(0, 1, "テスト")])
    raw = path.read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert "テスト" in raw.decode("utf-8-sig")
