"""Technology extraction: names from topics, description and README; no languages; no everyday words."""
import pandas as pd
import pytest

from discovery.preprocess.technologies import (
    extract_technologies,
    find_technologies,
    load_dictionary,
)


@pytest.fixture(scope="module")
def d():
    return load_dictionary()


def test_aliases_map_to_canonical_names(d):
    assert extract_technologies("REST API built with NestJS and Postgres", [], d) == ["nestjs", "postgresql"]


def test_topics_come_first_and_count_any_alias(d):
    assert extract_technologies("uses Docker", ["express", "spring-boot-api"], d) == ["express", "spring-boot", "docker"]


def test_languages_are_left_to_the_language_field(d):
    assert extract_technologies("Written in TypeScript and Python with Django", ["javascript"], d) == ["django"]


def test_everyday_words_are_not_technologies(d):
    text = "Next steps: go to the folder. An expression parser. Express yourself. Play/pause, Next/prev"
    assert extract_technologies(text, [], d, readme="run node index") == []


def test_everyday_words_count_as_names_mid_sentence(d):
    assert extract_technologies("An API built with Express and MongoDB", [], d) == ["express", "mongodb"]
    assert extract_technologies("", [], d, readme="Uses Node.js, next.js and Ruby on Rails") == ["nodejs", "nextjs", "rails"]


def test_names_inside_other_words_or_paths_do_not_match(d):
    assert extract_technologies("see react-native-maps and src/vue/x, expressionless", [], d) == []


def test_find_technologies_over_a_corpus(d):
    corpus = pd.DataFrame({"description": ["not specified", "A Laravel shop"], "topics": [["flutter"], []],
                           "readme": ["", "Stores data in MySQL"]})
    assert find_technologies(corpus, d) == [["flutter"], ["laravel", "mysql"]]
