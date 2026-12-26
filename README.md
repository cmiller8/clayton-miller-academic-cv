# Clayton Miller – Academic CV

Three versions of the CV are built from one shared source.

| Version | File | Purpose | Length |
|---|---|---|---|
| Full | `cv-full.tex` | Master record: every entry, chronological lists, no map | 27 pages |
| Long | `cv-long.tex` | Polished: themed publications (top 10 per subtheme), map, highlighted keynotes and sponsored talks as in cv-full, other talks and exams condensed, conference table | 17 pages |
| Short | `cv-short.tex` | SMU website: same structure, top 5 per subtheme, highlighted keynotes and sponsored talks as in cv-full, other talks by country, exam summary | 10 pages |

The frozen pre-split CV is kept in `legacy/` (`CV_2026-12.tex` / `.pdf`) for comparison; the single-file `CV.tex` it replaced is in the git history up to commit `f74a6f5`.
`CHANGELOG.md` records content changes up to that point.

## Where the content lives

| What | Source | Notes |
|---|---|---|
| Publications | `pubs.bib` | Biber data model in `cvdata.dbx` (adds the `eventshort` field) |
| Talks and examinations | `data/events.csv` | One row per event; `scripts/make_map.py` builds every list, the map and the statistics |
| Themes and subthemes | `data/themes.yml` | Names and one-sentence descriptions |
| Ranking overrides | `data/short_pubs.yml` | Pinned and excluded papers, other-professor discount |
| Everything else | `sections/*.tex` | One file per CV section, shared by all versions |
| Layout and macros | `sections/preamble.tex` | Version toggles, biblatex setup, polished-version macros |

Version-specific content is switched inside the section files with `\iffullcv`, `\iflongcv`, `\ifshortcv` and `\ifpolishedcv` (long or short).
Do not edit anything in `generated/` or `figures/events_map.pdf` by hand: the scripts below rewrite them.
The generated files are committed, so Overleaf never needs Python.

## Adding a paper

1. Add an entry to `pubs.bib` in the section for its type (`@article` = journal, `@inproceedings` = conference, `@unpublished` = preprint, `@incollection` = book chapter, `@misc` = editorial).
   Follow the existing entries:

   ```bibtex
   @article{Miller2025-make,
     author      = {Miller, C and Chua, YX and Quintana, M and Lei, B and Biljecki, F and Frei, M},
     author+an   = {1=corresponding},
     title       = {Make yourself comfortable: Nudging urban heat and noise mitigation with ...},
     journaltitle= {Building and Environment},
     volume      = {284},
     pages       = {113388},
     year        = {2025},
     doi         = {10.1016/j.buildenv.2025.113388},
     keywords    = {A, A2}
   }

   @inproceedings{Miller2022-smartwatch2,
     author      = {Miller, C and ...},
     title       = {...},
     eventshort  = {ACM BuildSys '22},
     publisher   = {ACM},
     pages       = {336--339},
     year        = {2022},
     doi         = {10.1145/3563357.3566135},
     keywords    = {A, A2}
   }
   ```

   - Authors: clean names, `Family, Initials` (`Chan, WR`, `Lorenz, C-L`, `van Ameijde, J`); they print as "Chan WR".
     Miller C is set in bold automatically wherever he appears.
   - `author+an = {N=corresponding}` prints a `*` after the N-th author (whoever the corresponding author is, Miller C included); separate several with `;`.
   - Printed formats (all three CVs; the title links to the DOI, else to `url`):
     journal `Authors. Title. Journal. Year;Volume:Pages.` (full journal name; `pages` = page range or article number);
     conference `Authors. Title. In: Proc. <eventshort> (<publisher>); Year. pp. Pages.` (use `eid` instead of `pages` for an article number: "Art. 132008");
     preprint `howpublished = {Preprint, SSRN}`, `addendum = {Under review}`;
     book chapter `editor`, `booktitle`, `publisher`.
     Volumes and pages can be taken from Crossref (`https://api.crossref.org/works/<doi>`).
   - In cv-long and cv-short an author list is cut after 6 names, but Miller C and the corresponding author always stay visible.
   - `keywords` = theme and subtheme from `data/themes.yml` (for example `{B, B3}`), or `{unassigned}` to keep the paper out of the themed lists.
   - Within each type, entries are listed newest first, in the order they appear in `pubs.bib`.
2. Re-run the ranking (next section) so the polished lists pick up the paper.
3. Build and run `python3 scripts/check_counts.py` if you want to confirm the full CV still contains every legacy entry.
4. `python3 scripts/check_authors.py` checks every printed author list in the three PDFs against the original `CV.tex` at commit `f74a6f5` (bold Miller C, `*` on the same person, same order; truncated lists keep Miller C and the `*`).

## Re-running the publication ranking

```sh
python3 scripts/rank_pubs.py --fetch   # about once a year: refresh citation counts, then rank
python3 scripts/rank_pubs.py           # re-rank from the committed data/citations.csv
```

The script writes `data/ranked_pubs.csv`, `generated/pubs_long.tex` (top 10 per subtheme) and `generated/pubs_short.tex` (top 5); the ranking picks the papers, and each subtheme lists them newest first.
Score = citations per year since publication × 1.5 when Miller C is first, corresponding or last author × 0.8 when another professor in `data/short_pubs.yml` is last or corresponding author (and Miller C is neither).
To force a paper in or out, add its key to `pinned` or `excluded` in `data/short_pubs.yml`.
The script docstring explains every option.

## Adding a talk or an examination

1. Add one row to `data/events.csv` (columns are documented at the top of `scripts/make_map.py`):
   - `type`: `keynote`, `invited talk`, `panel`, `workshop`, `conference seminar`, `guest lecture` or `PhD examination`.
   - `institution`, `city`, `country`, `lat`, `lon`, `year`, `mode` (`in-person`, `hybrid`, `online`, `remote`, `written`, `unspecified`).
     For online talks and remote examinations, use the host's city and coordinates; leave `lat`/`lon` empty if there is no host city (the event is then listed but not mapped).
     On the map, `in-person` and `hybrid` give filled markers; `online`, `remote`, `written` and `unspecified` give hollow ones.
   - `title` for talks; `candidate` and `role` for examinations.
   - `cv_section` (which full-CV list, for example `university_talks` or `exams_external`), `cv_order` (`0` puts it at the top of that list) and `cv_item` (a new unique id).
   - `cv_full_text`: the item exactly as it should print in the full CV (LaTeX, same style as the neighbouring rows).
2. Run `python3 scripts/make_map.py`.
   It rewrites the map, the full-CV lists, the condensed long/short lists and `generated/events_stats.tex` (counts used in the text and the map caption).
   It also prints every plotted location with its counts and panel, and checks every map label at print size; if a check fails, the figure is not written (add the city to `NUMBERED` in the script or adjust the layout).

## Other generated pieces

| Script | Reads | Writes |
|---|---|---|
| `scripts/funding_totals.py` | hidden amounts in `sections/funding.tex` | `generated/funding_stats.tex` (rounded totals), `generated/funding_polished.tex` (role, title, years) |
| `scripts/conference_table.py` | conference list in `sections/service.tex` | `generated/conference_table.tex` (one row per series, linked to the event pages) |

Re-run them after editing funding or conference service.
Grant amounts and co-PIs stay in `%` comments; only the rounded totals are printed (polished versions).
In the conference table each series name links to its most recent event, and each year in the Role(s) column links to that year's event (the first `\href` of its item in `sections/service.tex`; items without a link print the year as plain text).
If a new conference matches no series, `conference_table.py` stops and names the item: add a pattern to `SERIES` in the script.
Journal and grant reviewing are written once in `sections/service.tex` (`\cvrevjournal`, `\cvgrantreview`); the full CV prints the list, the polished versions print one line (`\cvrevjournal*` marks the journals named in that line).

## Building

### Locally

Requirements: a TeX distribution with `pdflatex` and `biber`; Python 3 with `pip install -r requirements.txt` only for the scripts.

```sh
./build.sh              # all three versions
./build.sh long short   # selected versions
```

Each version runs pdflatex → biber → pdflatex → pdflatex and prints its page count and warnings.
Publication counts ("N journal articles") come from the `.aux` file, so they need the full sequence.

### In Overleaf

1. Upload or sync the whole repository (including `generated/`, `figures/`, `cvdata.dbx` and `origpagecounting.sty`).
2. Menu → Settings: Compiler = pdfLaTeX, Main document = `cv-long.tex` (or `cv-full.tex` / `cv-short.tex`).
3. Recompile.
   Overleaf runs biber automatically because of `backend=biber`; if references show as `??`, use "Recompile from scratch".

Overleaf cannot run the Python scripts: run them locally, commit the regenerated files and sync.
