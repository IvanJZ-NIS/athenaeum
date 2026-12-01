# Day 7.6 bookmark motion, themes, and philosophy

The learner bookmark keeps the Day 7.5 emblem, stitching, brass eyelet, and V-notch. The space freed by its portrait now holds three larger links. Their temple, book, and hourglass illustrations are decorative SVGs. Each link keeps its text and can be activated immediately. Keyboard focus and mouse hover trigger the illustrations where motion is enabled. Touch navigation uses the same links.

## Lumen and Noctis

Use the candle beside the account menu to change themes. Standalone learner pages have the same candle beside the return link. The candle is lit in Lumen and shows a wick in Noctis. It releases a brief puff of smoke on extinguishing and grows a flame on reigniting. Reduced-motion settings disable decorative motion while preserving the button's visible theme and focus state.

`app/static/css/theme.css` defines the Noctis palette. Workspace styles keep their Lumen colors as fallbacks. The original sign-in page keeps its existing Tailwind layout and reads the same palette. The Curator's Desk keeps its existing theme.

A synchronous head script reads `athenaeum-theme` before the page styles render. The browser stores only the value `lumen` or `noctis`. The setting persists through navigation and sign-out, and changes sync between open tabs. If storage is blocked, the switch still works on the current page. No database migration is needed.

## Daily philosophy

The Desk used to rotate through thirty Marcus Aurelius excerpts with one portrait. The Archive and Study Tracker showed fixed Marcus Aurelius excerpts. All three now use the same catalog and quote service with their own subjects.

| Workspace | Theme |
| --- | --- |
| Sanctuary Desk | Wisdom and living well |
| The Archive | Knowledge and understanding |
| Study Contemplation Tracker | Time and intention |

The learner's local calendar date determines each selection. The default timezone is Asia/Manila. The rotation staggers authors across themes, alternates available authors by day, and keeps each quote coupled to its own portrait and attribution. An empty theme uses the active catalog. If the catalog is unavailable, the panel displays a short unavailable message.

- **Marcus Aurelius** is quoted from George Long's translation. The portrait is the existing 1583 Cavalieri engraving digitized by Biblioteca comunale di Trento and released under CC0 1.0. [Meditations](https://standardebooks.org/ebooks/marcus-aurelius/meditations/george-long/text/single-page) · [Portrait and credit](https://commons.wikimedia.org/wiki/File:Antoninus_Marcus_Aurelius.jpg)
- **Epictetus** is quoted from Thomas Wentworth Higginson's translation. The portrait is Henri Bonnart's engraving from around 1700, marked public domain. [Enchiridion §5](https://en.wikisource.org/wiki/Page:The_Works_of_Epictetus,_translated_by_Thomas_Wentworth_Higginson,_2nd_edition.djvu/472) · [Discourses III.10](https://en.wikisource.org/wiki/The_Works_of_Epictetus,_His_Discourses,_in_Four_Books,_the_Enchiridion,_and_Fragments/Book_3/Chapter_10) · [Discourses III.23](https://en.wikisource.org/wiki/Page:The_Works_of_Epictetus,_translated_by_Thomas_Wentworth_Higginson,_2nd_edition.djvu/336) · [Portrait and credit](https://commons.wikimedia.org/wiki/File:Epictetus_-_Henri_Bonnart_engraving_c._1700.png)
