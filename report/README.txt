Constraint-Aware and Travel Planning Agent for Da Nang

Compile main.tex with XeLaTeX and BibTeX. In Overleaf select XeLaTeX as the
compiler and main.tex as the main document. The project contains all charts
as vector PDFs. It requires no network services, shell escape, or local fonts.
For a local TeX Live installation run latexmk -xelatex main.tex.

The cover omits empty fields. To add personal information locally, create
metadata.local.tex next to main.tex. Git ignores this file. For example:

  \renewcommand*{\ReportAuthor}{Your name}
  \renewcommand*{\StudentID}{Your student ID}

Do not include this local file when sharing a public source archive.

Chapter 7 accepts the following optional screenshots, all in PNG format.
  figures/screenshots/request.png
  figures/screenshots/itinerary.png
  figures/screenshots/comparison.png
Use the trip form, schedule and comparison panels, respectively. Crop out any
personal information. Captions and figure numbers appear when files are present.

Chapter 5 defines the design and metrics. Chapter 6 refers to the archived
data in the project repository under evaluation/results/b5-v1-comparison.
The benchmark contains no live weather calls.
