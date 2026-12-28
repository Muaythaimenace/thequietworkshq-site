# thequietworkshq.com

The Quiet Works website is served from the main branch by GitHub Pages at https://thequietworkshq.com.

## Keeping the export in sync

- Begin with the current main branch, including the episode and thumbnail publishers under `.github/scripts/`. The original channel export tool lives separately. An older full export can replace later improvements, so review its diff before publishing.
- Keep the language templates in `.github/templates/` and episode details together. The publisher verifies the source of translated notes, builds the article pages, updates galleries and search, and refreshes the RSS feed and sitemap. Preserve independently written pages and the publisher’s integrity checks.
- Homepage and topic descriptions are permanent editorial copy in each language. Keep the homepage meta, Open Graph, Twitter, Organization and WebSite descriptions aligned. For each topic, keep the same localized text in `data-topic-summary`, the three meta tags and the CollectionPage description. New releases update the galleries and article summaries independently.
- The six primary topics stay discoverable. Each secondary topic marked `<!-- episode-topic -->` enters the sitemap when the same film has a registered cover and sourced, complete editions that explicitly name that topic in all seven languages. Search keywords alone cannot enable it.
- The existing thumbnail publisher also renders approved Short entries on the seven Videos pages. Keep the original artwork and fallback files when updating responsive images.
- Run the offline test suite with Python 3.12 and the Pillow version in the release workflows. From the repository root run `python -B -m unittest discover -s .github/scripts -p "test_*py"`. These tests use temporary sites and mocked network responses.
- Check the published pages after deployment. IndexNow notifications in the existing publication workflows require the changed public responses to match the release. Google indexing is separate.

## Articles for finished films

Each released full-length film gets one original article at its existing blog address. Use the final film, chapter list and research record. A subject, trailer, Short or feed description alone cannot create an article.

Keep drafts, private evidence and unreleased film IDs out of Git. The existing full-video publisher checks the public YouTube playlist for this channel, the full film ID, publication time, description, chapter times, article and sources. A missing or mismatched article for the latest release leaves the last complete version intact.

For approved copy waiting on YouTube, keep the full records locally and use `approved_articles.pack` with pairs of timezone-aware earliest release times and reviewed JSON bytes. The result is a transport string. Keep it private and store it only as the encrypted Actions secret `TQW_APPROVED_FILM_ARTICLES_V1`. Include all outstanding approvals when replacing that secret. Remove a withdrawn approval before release. Avoid printing the package, putting it in a command line or committing it.

The publisher looks up a record only for a full film in the channel’s validated public feed. Passing the earliest release time alone does nothing. Each new record enters `.github/episode-details/<video-id>.json` in the same commit as the article, chapter links and sources. The private package cannot overwrite a published article. Make corrections and add translations to the published record. For a film already public, the approved record can also be added directly after checking the release.

Use the English record in that directory as a working example. Write a section per final chapter with original context, numbered citations and a short explanation of what each source supports. Include the full research list, even when a reference did not fit on YouTube. Use stable public publisher links. Keep any access limits or named-only exceptions clear. Sources and section references are numbered from 1. Set the article format to `film-article-v1`. Use the description digest in `film_article.py` and the actual full-film running time in seconds. An English-only article is labelled as such until all seven editions are available.
