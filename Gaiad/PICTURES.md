# Pictures beside the verse

`Gaiad/pictures.tsv` puts a picture beside a stanza, on the site and in the book (PDF, EPUB, Word, OpenDocument). The chapter files are never
touched, so pictures can be swapped at any time (Emma, 2026-12-23: "The images are ... likely a lot more subject to changes between versions over time.").

- `chapter`: the chapter's number. `verse`: words that stand in one stanza of it, without tags; the picture goes with the first stanza that has them.
  If the verse changes and the words are gone, the picture is left out and the build says so; nothing else stops.
- `file`: a file in `static/gaiad-pictures/`. `caption`: deadpan, inside the story, never explaining; may be empty.
- `author`, `licence`, `source`: printed with the pictures at the end of the chapter. Only public-domain and freely licensed pictures go here.
  **Look at the picture on the source page before crediting it:** a file of the same name is often a different picture.

The first ones are the old Gaiad's own pictures and captions, for the chapters that retell the same story (Emma, 2026-12-22: "we'd be sort of importing
them in to begin with", "render these images like on the side, and render them in the PDF").
