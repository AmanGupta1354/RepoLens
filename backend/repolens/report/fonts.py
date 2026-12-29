"""The fonts of the PDF report: the ones of the page, as files that a PDF can carry inside.

No font has every character. This module says which font can show a character, so that nothing disappears.
"""

from pathlib import Path

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont

HEADING, TEXT, BOLD, CODE = "Heading", "Text", "Text-Bold", "Code"
EAST_ASIAN = "STSong-Light"  # Chinese and Japanese. Not inside the PDF: the program that opens it brings the letters
MISSING = "□"  # stands for a character that none of our fonts has, such as an emoji

for _name in (HEADING, TEXT, BOLD, CODE):
    pdfmetrics.registerFont(TTFont(_name, str(Path(__file__).parent / "font_files" / f"{_name}.ttf")))
pdfmetrics.registerFont(UnicodeCIDFont(EAST_ASIAN))
pdfmetrics.registerFontFamily(TEXT, normal=TEXT, bold=BOLD, italic=TEXT, boldItalic=BOLD)


def can_show(font: str, char: str) -> bool:
    return ord(char) in pdfmetrics.getFont(font).face.charToGlyph


def font_for(char: str, wanted: str) -> str | None:
    """The wanted font if it has the character, else another one that has it, else None."""
    for font in (wanted, CODE):  # the code font has arrows, Greek and Cyrillic
        if can_show(font, char):
            return font
    return EAST_ASIAN if "\u3000" <= char <= "\u9fff" or "\uff00" <= char <= "\uffef" else None
