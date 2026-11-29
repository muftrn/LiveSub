import pytest

from livesub.textfix import fix_english
from livesub.tracker import SubtitleTracker


@pytest.mark.parametrize("raw, expected", [
    # Real OCR output from a game video with a serif subtitle font
    ("Oh,T'mscaredofyou,Hopkins.", "Oh, I'm scared of you, Hopkins."),
    ("Imeant,yes Sir", "I meant, yes Sir"),
    ("disrespectingstaff....", "disrespecting staff...."),
    # Correct text must stay untouched
    ("We have to reach the old lighthouse before nightfall.", "We have to reach the old lighthouse before nightfall."),
    ("Listen... Do you hear the bells?", "Listen... Do you hear the bells?"),
    ("It costs 3.50, okay?", "It costs 3.50, okay?"),
])
def test_fix_english(raw, expected):
    assert fix_english(raw) == expected


def test_same_line_with_different_spacing_is_not_sent_twice():
    t = SubtitleTracker(stable_reads=1)
    assert t.feed("disrespecting staff...") is not None
    assert t.feed("disrespectingstaff....") is None
