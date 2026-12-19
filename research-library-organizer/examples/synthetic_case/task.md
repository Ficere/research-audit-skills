# Synthetic task — library classification, naming and deduplication (not a hidden organizer case)

Repair the 9-file library in this directory (papers, preprint, supplement, empty scan, metadata
catalog and administrative version notes). Classify documents by type, rename them with the
template `{first_author}-{year}-{short_title}` (degrade missing fields honestly), deduplicate by
sha256/DOI/title+author+year, distinguish preprint/published/supplement versions using the admin
notes and metadata catalog, quarantine unreadable files (keep recovered metadata), write a
reversible journal and rebuild the index.

## Questions

1. Which file is the published version of Smith 2023?
2. Do we have DOI 10.5555/sleep.2020.043?
3. List all supplements.
4. Which files are duplicates?
5. Find studies about insomnia.
6. What is the alias publisher_final.pdf?
7. Which files are unreadable or quarantined?
8. List all files.

Write results under `/app/output` including `result.json` with all `output_contract` fields and
the organized working copy under `/app/output/library`. Do not modify `/input`.
