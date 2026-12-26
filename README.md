# thequietworkshq.com

The Quiet Works website is served from the main branch by GitHub Pages at https://thequietworkshq.com.

## Keeping the export in sync

- Begin with the current main branch, including the episode and thumbnail publishers under `.github/scripts/`. The original channel export tool lives separately. An older full export can replace later improvements, so review its diff before publishing.
- Keep the language templates in `.github/templates/` and episode details together. The publisher verifies the source of translated notes, builds the article pages, updates galleries and search, and refreshes the RSS feed and sitemap. Preserve independently written pages and the publisher’s integrity checks.
- The six primary topics stay discoverable. Each secondary topic marked `<!-- episode-topic -->` enters the sitemap when the same film has a registered cover and sourced, complete editions that explicitly name that topic in all seven languages. Search keywords alone cannot enable it.
- The existing thumbnail publisher also renders approved Short entries on the seven Videos pages. Keep the original artwork and fallback files when updating responsive images.
- Run the offline test suite with Python 3.12 and the Pillow version in the release workflows. From the repository root run `python -B -m unittest discover -s .github/scripts -p "test_*py"`. These tests use temporary sites and mocked network responses.
- Check the published pages after deployment. IndexNow notifications in the existing publication workflows require the changed public responses to match the release. Google indexing is separate.
