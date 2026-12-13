import pytest
from evalgate.normalize import normalize

@pytest.mark.parametrize("a,b", [
    ("مُحَمَّد", "محمد"),            # tashkeel
    ("جمـــيل", "جميل"),             # tatweel
    ("إسلام أحمد آمنة ٱلله", "اسلام احمد امنه الله"),  # alef forms + ة
    ("مستشفى", "مستشفي"),            # alef maqsura
    ("مؤتمر سائل", "موتمر سايل"),     # hamza seats
    ("١٥ ۲۰", "15 20"),              # Arabic-Indic + Persian digits
    ("نعم، شكراً؟!", "نعم شكرا"),    # Arabic punctuation + tanween
    ("  Hello   WORLD. ", "hello world"),
])
def test_arabic_equal(a, b):
    assert normalize(a) == normalize(b)

def test_basic_keeps_arabic_letters_distinct():
    assert normalize("مدرسة", "basic") != normalize("مدرسه", "basic")
    assert normalize("Hi, there!", "basic") == "hi there"

def test_none_is_identity():
    assert normalize(" X، ", "none") == " X، "

def test_bad_mode():
    with pytest.raises(ValueError):
        normalize("x", "fancy")
