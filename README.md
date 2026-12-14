# BloomIndex — complete Full-stack app command-line tool example app

Want to run your own command-line tool without paying for SaaS? **BloomIndex** is a free, Apache-2.0-licensed Full-stack app project that you can clone and self-host today. BloomIndex is a single-file, standard-library-only Python CLI that gives beekeepers a pollen and nectar calendar for the temperate Northern Hemisphere, plus hive inspection notes that are automatically linked to whate…. Every BloomIndex feature — every screen, every seed record — is here. [Open BloomIndex on cenius.ai](https://cenius.ai/marketplace/p/bloomindex?ref=gh&utm_campaign=bloomindex-webapp) to modify it without writing code.


[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE) ![Stack](https://img.shields.io/badge/Stack-Full--stack%20app-3b82f6) [![Built with cenius.ai](https://img.shields.io/badge/Built%20with-cenius.ai-8b5cf6)](https://cenius.ai)

[![Open in cenius.ai](https://img.shields.io/badge/▶%20Open%20%26%20edit%20in-cenius.ai-8b5cf6?style=for-the-badge)](https://cenius.ai/marketplace/p/bloomindex?ref=gh&utm_campaign=bloomindex-webapp)

> **▶ [Open & edit in cenius.ai](https://cenius.ai/marketplace/p/bloomindex?ref=gh&utm_campaign=bloomindex-webapp)** — one click to an editable workspace: describe changes in plain English, get an instant preview, one-click deploy and host. Modifications made on the platform come with full rebrand & relicense rights.

_Local clone? See [Quick start](#quick-start) below. cenius.ai is the zero-setup path._

## Demo

![BloomIndex demo — command-line tool built with Full-stack app](.github/media/hero.gif)

▶ **[See it in action](https://cenius.ai/marketplace/p/bloomindex?ref=gh&utm_campaign=bloomindex-webapp)** — full demo on the project page · [MP4](.github/media/demo.mp4)

## Screenshots

<img src=".github/media/shot-1.png" width="32%" alt="BloomIndex command-line tool screenshot 1"/>

## Usage guide

Five subcommands, one bundled dataset, one local JSON store. Every example below
is copy-pasteable and exits 0.

### 1. `source` — the reference set

```console
$ bloomindex source
$ bloomindex source lavender
$ bloomindex source apis
```

* No query lists all 30 sources alphabetically on one aligned grid: name, Latin
  name, bloom window, nectar value (N), pollen value (P), pollen colour.
* A query matches a partial common name, a partial Latin name or the source id,
  and prints the full record for every match: window plus its length in days,
  pollen colour, nectar and pollen values out of 5, and the beekeeper's field
  note.
* No match prints `no source matches "<query>"` and three example queries; the
  exit code is 0 because an empty search is not an error.
* `N = 0` means a pollen-only source: bees collect the pollen, there is no nectar
  reward worth the trip (hazel, alder, poppy).

### 2. `calendar` — the forage year

```console
$ bloomindex calendar
$ bloomindex calendar --month 6
$ bloomindex calendar --month 12
```

* The full calendar prints twelve month blocks; each block lists every source
  whose bloom window overlaps that month, with its start and end dates.
* `--month N` prints a single month in detail: every field for every source in
  bloom that month.
* Windows may wrap the new year. Mahonia (`Nov 20 - Jan 02`) appears in both the
  December and the January block, marked `wraps the new year`.
* A month with nothing in bloom prints one line and points at the nearest month
  that has sources.
* `--month 13` prints one line on stderr and exits 2.

_Full guide: [`USAGE.md`](USAGE.md)_

## Features

- Bundled temperate bloom dataset with source lookup
- Twelve-month bloom calendar
- What is blooming on a date
- Hive inspection note capture with auto-linking
- Browse, filter and delete inspection notes
- Data-file safety and CLI error handling

## Quick start

```bash
./install.sh   # installs dependencies + seeds demo data
```

See [`INSTALL.md`](INSTALL.md) for full setup and usage instructions.

## Architecture

`install.sh` provisions dependencies and seeds demo data so the app starts with something real to explore. The Full-stack app codebase (13 files) is self-contained — no external services needed to evaluate it. Top-level layout: `tests/`. For environment-specific setup, see [`INSTALL.md`](INSTALL.md).

## FAQ

### How do I run BloomIndex on my own server?

Grab the repo and run `./install.sh` — it handles packages and seed data in one go. After that, [`INSTALL.md`](INSTALL.md) walks you through starting the server. No external accounts required.

### Can I rebrand or white-label BloomIndex?

Yes. You can edit the source directly under the MIT license, or [remix it on cenius.ai](https://cenius.ai/marketplace/p/bloomindex?ref=gh&utm_campaign=bloomindex-webapp) — the platform route grants full rebrand and relicense rights over your derivative.

### Which technology stack does BloomIndex use?

The app is built with Full-stack app. What you see in this repo is the full production source, demo data included. Highlights include browse, filter and delete inspection notes.

### Is there a no-code way to modify BloomIndex?

Describe what you want changed on [cenius.ai](https://cenius.ai/marketplace/p/bloomindex?ref=gh&utm_campaign=bloomindex-webapp) — no code editing needed; the platform produces a fresh build you can download and deploy.

### Is BloomIndex free for commercial use?

Yes — Apache-2.0-licensed, so commercial use, modification, and distribution are all permitted. Read the full terms in [LICENSE](LICENSE).

## License & rebranding

Released under the [Apache License 2.0](LICENSE) (© 2026 Cenius AI) — free for personal and commercial use. The Cenius name/logo are trademarks (see NOTICE).

**Need a customized version?** [Remix this app on cenius.ai](https://cenius.ai/marketplace/p/bloomindex?ref=gh&utm_campaign=bloomindex-webapp) — modifications made on the platform come with **full rebrand & relicense rights** over your derivative.

## Built with cenius.ai

This entire application — code, design, seeded demo data — was generated on **[cenius.ai](https://cenius.ai)** from a plain-English description.

- 🚀 [Build your own app on cenius.ai](https://cenius.ai)
- 🎛️ [Remix BloomIndex on the marketplace](https://cenius.ai/marketplace/p/bloomindex?ref=gh&utm_campaign=bloomindex-webapp) — open it in a workspace, prompt for changes, and ship your own version.

More open-source apps: [the Cenius-ai catalog](https://github.com/Cenius-ai) · [showcase index](https://github.com/Cenius-ai/showcase)
