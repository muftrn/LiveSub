from livesub.tracker import SubtitleTracker
from livesub.translate import split_sentences


def test_split_sentences():
    assert split_sentences("Stay close. The bridge won't hold! Why? ok") == [
        "Stay close.", "The bridge won't hold!", "Why?", "ok",
    ]


def feed_all(tracker, texts):
    return [(e.kind, e.text) if e else None for e in map(tracker.feed, texts)]


def test_shows_line_once_it_is_stable():
    t = SubtitleTracker(stable_reads=2)
    assert feed_all(t, ["Hello there", "Hello there", "Hello there"]) == [None, ("show", "Hello there"), None]


def test_ocr_jitter_counts_as_same_line():
    t = SubtitleTracker(stable_reads=2)
    events = feed_all(t, ["We must reach the lighthouse.", "We must reach the Iighthouse."])
    assert events[1] is not None and events[1][0] == "show"


def test_typewriter_text_waits_until_complete():
    t = SubtitleTracker(stable_reads=2)
    events = feed_all(t, ["Keep", "Keep your torch", "Keep your torch low.", "Keep your torch low."])
    assert events == [None, None, None, ("show", "Keep your torch low.")]


def test_clears_after_empty_reads():
    t = SubtitleTracker(stable_reads=1, clear_after=2)
    assert feed_all(t, ["Line one", "", ""]) == [("show", "Line one"), None, ("clear", "")]


def test_new_line_after_previous():
    t = SubtitleTracker(stable_reads=1)
    assert feed_all(t, ["First line", "Second line"]) == [("show", "First line"), ("show", "Second line")]


def test_single_stray_glyph_is_ignored():
    t = SubtitleTracker(stable_reads=1)
    assert feed_all(t, ["|", "."]) == [None, None]
