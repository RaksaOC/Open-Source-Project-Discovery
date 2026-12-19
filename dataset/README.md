# Dataset

`corpus.csv` is the corpus every search method and every result in this project uses: **8,223 public GitHub
repositories × 22 columns** (61 MB, UTF-8). It is a CSV copy of `backend/data/processed/corpus.parquet`, the same
rows and values, with the `technologies` column filled by the current cleaning step.

## How it was made

1. **Collect:** the GitHub REST API, 452 searches over 12 application domains × 12 frameworks, plus 10 unrelated
   topics (about 10% of the corpus). Up to 84 repositories were drawn at random per slice (seed 42): 8,657 in all.
2. **Clean:** READMEs turned into plain text (badges, images, code and link URLs removed) and cut at 20,000
   characters. Repositories with no README and no description (23) and non-English ones (411) were dropped,
   leaving 8,223.
3. **Technologies:** frameworks, libraries and databases found in the description, topics and README
   (`backend/config/technologies.yaml`): 7,010 repositories have at least one.

The settings are in `backend/config/config.yaml`, the code in `backend/src/discovery/`.

## Columns

| Column | Meaning |
|---|---|
| `full_name` | `owner/repository`, the unique id |
| `url` | link to the repository on GitHub |
| `name` | repository name |
| `description` | GitHub description (`not specified` when empty) |
| `readme` | cleaned README text, at most 20,000 characters |
| `topics` | GitHub topics |
| `languages` | bytes of code per language, as JSON |
| `language` | main language |
| `technologies` | technology names found in the text |
| `complexity` | level (`not specified`: not detected yet) |
| `stars`, `forks`, `open_issues` | GitHub counts when fetched |
| `license` | licence id |
| `created_at`, `pushed_at` | created and last pushed (ISO time) |
| `contributors` | top contributors (up to 30) |
| `found_by` | ids of the searches that found it |
| `selected_by` | slices (`domain\|framework`) it was drawn for; the silver evaluation labels use this |
| `readme_raw_chars` | README length before cleaning |
| `english_share` | share of English stop words, the language check |
| `words` | words after cleaning |

List columns (`topics`, `technologies`, `contributors`, `found_by`, `selected_by`) are joined with `; `.

## Loading it

```python
import pandas as pd
corpus = pd.read_csv("dataset/corpus.csv", keep_default_na=False)
```

## Source and terms

Public repository metadata and READMEs from the GitHub REST API, collected with an authenticated token within
the rate limits, in November 2026. Each README keeps its owner's copyright and licence; it is included only so
the course results can be checked, and `url` links every row back to its repository.
