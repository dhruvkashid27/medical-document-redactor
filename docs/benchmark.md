# Phileas vs Presidio on two synthetic medical reports

Presidio matched 21 of 41 annotated values (51.2%) and Phileas matched 9 (22.0%). The configurations differed most on names. Presidio matched 12 of 18 name fields. The Phileas policy had no name filter. Excluding names, both matched 9 of 23 values, with different strengths.

## Exact matches on reference text

| Field | Annotated | Phileas | Presidio |
|---|---:|---:|---:|
| Patient names | 4 | 0 | 2 |
| Staff names | 9 | 0 | 5 |
| Facilities and departments | 5 | 0 | 5 |
| Contact details | 5 | 3 | 0 |
| Dates of birth | 2 | 2 | 2 |
| Date and time | 6 | 3 | 6 |
| Medical identifiers | 7 | 0 | 0 |
| Addresses | 2 | 0 | 0 |
| Age | 1 | 1 | 1 |
| Total | 41 | 9 | 21 |

Six values matched both engines, three matched Phileas alone and 15 matched Presidio alone. Their union covers 24/41 (58.5%). That leaves 17 unmatched. A combined system still needs evaluation for false positives. Neither configuration matched any of the seven medical identifiers in full.

## What the results tell us about each tool

**Phileas.** The Python package used here is [phileas-redact](https://github.com/philterd/phileas-python), installed with `pip install phileas-redact`. Our code builds a policy in Python and reads the filter type and applied flag for each match. That gives reviewers an explanation such as phone-number or date. It covered three contact values that Presidio missed. Its configured policy left all 18 name fields unmatched. Filter names also need review: in the separate PNG demo, a numeric medical record number triggered a driver's-license filter. A correct masking decision can carry an incorrect entity type.

**Presidio.** The [Presidio Analyzer](https://github.com/microsoft/presidio) configuration used English recognizers and a spaCy model. It matched 12 of 18 name fields and all six date/time fields. It missed all five contact values and all seven medical identifiers in this sample. Running it also requires the separate language model listed in the benchmark requirements. Names or IDs presented in surrounding sentences may score differently from the isolated values tested here.

**Decision for this project.** Presidio is a candidate for name coverage and Phileas for explicitly configured contact rules. A union of their matches added only three exact values over Presidio alone. Before changing the masking policy, evaluate both on the same complete pages with ordinary clinical terms as negative examples. Measure wrong entity types, unnecessary redactions and missed identifiers separately. The pilot did not time either detector.

## How the pilot worked

The [runner](../benchmarks/benchmark_pib.py) used two [Paint It, Black](https://huggingface.co/datasets/disi-unibo-nlp/paint-it-black) pages, MRI row 0 and CT row 104. Base and hard versions share annotations, so the table counts each base annotation once. The pilot supplied each reference value in isolation to both engines. A match required one span from the first character through the last, regardless of predicted type. A partial match counted as a miss. These are exact-span recall figures on labeled values. They cannot establish precision or full-document performance.

- Phileas Redact 1.0.0 used applied REDACT spans for email, SSN, date, phone, street address, passport, driver's license, credit card and age.
- Presidio Analyzer 2.2.366 used English spaCy en_core_web_sm 3.8.0 with a score threshold of 0.5.
- RapidOCR 1.4.4 separately read the annotated crops. Text was compared after whitespace normalization. These OCR strings did not feed the two detector scores.

| Page | OCR exact | Phileas | Presidio | Fully black PNG / PDF regions |
|---|---:|---:|---:|---:|
| US MRI base | 6/16 | 3/16 | 9/16 | 16/16 each |
| US MRI hard | 6/16 | 3/16 | 9/16 | 16/16 each |
| Canadian CT base | 8/25 | 6/25 | 12/25 | 25/25 each |
| Canadian CT hard | 13/25 | 6/25 | 12/25 | 25/25 each |

The [MRI verification page](../data/verify.pdf) shows the cost of masking nearly all detected text. The conservative pipeline blacked out every annotated rectangle and removed clinical narrative too. The 34 OCR regions are lines or fragments, distinct from the 16 labeled identifiers. Full black coverage alone cannot establish privacy or utility.

## Reproduction and next steps

From the project root after installing the package, run

~~~shell
python -m pip install -r benchmarks/requirements-benchmark.txt
python -m benchmarks.benchmark_pib
~~~

The runner writes to output/pib-pilot. Keep generated files local. Compare against the [recorded summary](../data/summary.json) and [per-annotation flags](../data/entities.csv), which omit the source strings. Filter the CSV to samples ending in -base to reproduce the 41-value table.

Next, align name and medical ID rules, add negative examples, and test entire documents with surrounding context. Report false positives, missed identifiers, preserved clinical text and runtime. Compare EasyOCR and RapidOCR separately on identical pages and hardware with the downstream masking policy held fixed. EasyOCR has no result in this pilot.

## Later experiment: RapidOCR versus EasyOCR

The team reports that EasyOCR led its earlier internal OCR comparisons. RapidOCR was absent from those comparisons, and this pilot ran RapidOCR alone. The two sets of results cannot rank the engines against each other.

1. Freeze the same input pages, resolution, hardware, package versions and language settings. Pair clean and degraded versions by source document and keep additional documents for a held-out evaluation.
2. Give each recognizer the same labeled crops. Score exact transcription and character error rate. Then run both on whole pages to count missed text regions and measure box overlap.
3. Send both OCR outputs through the same entity recognizer and masking policy. Compare missed identifiers, clinical text unnecessarily covered, and processing time per page after warm-up. Report the per-document differences alongside totals.
