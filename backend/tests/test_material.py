"""What a repository says about itself. Styling and code must not be mistaken for its words."""

import pytest

from repolens.summary.material import SENTENCES_PER_FILE, collect, is_sentence, pick_documents, sentences_of

PAGE = """import { Card } from './our own nice card'
// this comment stands near the top
export default function Meals() {
  return (
    <Card className="p-4 text sm flex grow">
      <h1>Choose a meal for tonight</h1>
      <p>
        We cook it in your street.
      </p>
      <path d="M12 21 C 5 5 L 3 3 Z" />
      <button aria-label="Pay for the meal">{price}</button>
    </Card>
  )
}
"""


def test_the_main_readme_comes_first_and_deep_or_formal_files_are_left_out():
    texts = dict.fromkeys(
        ["web/README.md", "package.json", "src/app.py", "docs/guide.md", "README.md", "a/b/c/README.md", "LICENSE.md", "CHANGELOG.md"], "x"
    )
    assert pick_documents(texts | {"index.html": " "}) == ["README.md", "package.json", "web/README.md", "docs/guide.md"]


def test_the_sentences_of_a_page_are_found_with_their_lines():
    found = dict(sentences_of("web/Meals.jsx", PAGE))
    assert found == {
        2: "this comment stands near the top", 6: "Choose a meal for tonight", 8: "We cook it in your street.", 11: "Pay for the meal",
    }  # fmt: skip


def test_in_other_code_only_texts_and_the_first_lines_count():
    code = '"""Prices the meals of an order."""\n' + "\n" * 20 + "# this comment is about details\nraise Error('The kitchen is closed today')\n"
    assert sentences_of("app/shop.py", code) == [(1, "Prices the meals of an order."), (23, "The kitchen is closed today")]


@pytest.mark.parametrize("text", ["M12 21 C 5 5", "p-4 text-sm flex", "x", "const a = b", "two words", "https://a.b/c d e"])
def test_code_is_no_sentence(text):
    assert not is_sentence(text)


def test_every_file_in_the_material_has_an_id():
    texts = {
        "web/Meals.jsx": PAGE, "README.md": "# Tasty\nMeals from your street.\n", "web/landing.html": "<p>Order it before seven today</p>",
        "tests/test_meals.jsx": PAGE, "data.csv": "this is not a page", "empty.jsx": "",
    }  # fmt: skip
    material = collect({"web/Meals.jsx": "F1", "tests/test_meals.jsx": "F2", "empty.jsx": "F3"}, texts)
    assert material.documents == "=== D1 README.md ===\n1| # Tasty\n2| Meals from your street."
    assert "=== F1 web/Meals.jsx ===\n2| this comment" in material.words and "=== D2 web/landing.html ===" in material.words
    assert "F2" not in material.words and "data.csv" not in material.words
    assert material.ids["README.md"] == "D1" and material.ids["web/landing.html"] == "D2" and "data.csv" not in material.ids


def test_much_text_is_cut():
    pages = {f"p{n}.html": "\n".join(f"<p>This is sentence {'x' * 200} number here</p>" for _ in range(60)) for n in range(40)}
    words = collect({}, pages).words
    assert words.count("===") // 2 < 40 and max(block.count("\n") for block in words.split("\n\n")) == SENTENCES_PER_FILE


def test_a_repository_without_words_is_no_problem():
    material = collect({}, {})
    assert (material.ids, material.documents, material.words) == ({}, "", "") and "(none)" in material.as_data()
