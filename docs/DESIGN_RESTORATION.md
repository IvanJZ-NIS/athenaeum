# Day 7.5 Sanctuary restoration

The visual reference is the dashboard in commit `334f721`, which retained the Google Stitch Peripatetic Wisdom emblem and bookmark. The Day 7 dashboard introduced a new bookmark component with a text monogram, a flatter ribbon, and no upper-right account control. Day 7.5 restores the original emblem as a local PNG and brings back the sage ribbon, stitched border, brass eyelet, V-notch, framed portrait, and circular account initial. The navigation contains the Desk, Archive, and Study Contemplation Tracker. The historical Kant image did not load in the reference capture. The bookmark uses the existing CC0 Marcus Aurelius engraving, with image attribution. The floating Correspondence control is a new implementation in the restored palette.

## How the templates fit together

`base.html` provides the HTML head and document structure. A layout uses Jinja's `extends` to inherit that structure and fills the named `shell` block. An individual page fills the layout's `content` block with its own forms and data. A component uses `include` where the same markup appears on multiple pages. Editing the bookmark component updates every page that includes it through the Sanctuary layout.

| Template | Pages |
| --- | --- |
| `sanctuary_layout.html` | Desk, Archive and nested learning workspaces, Study Contemplation, Planner, and other learner workspaces |
| `standalone_layout.html` | Scholar Profile, Correspondence, focused flashcard review, and quiz taking or preview |
| `admin_layout.html` | Curator's Desk |

Archive and Study Contemplation use a 70/30 split in the area beside the bookmark at desktop widths of 1200 px and up. The shared reflection panel stacks below the workspace on smaller screens. Its Archive and Study passages come from the existing verified quotation catalog. The floating Correspondence button uses space beside the workspace so it stays clear of calendar and timer controls.

Daily Recollection lives at `/archives/#daily-recollection`. The old `/dialectics/` address redirects there. Global, per-archive, and per-deck review still use the same scheduler and records. The old `/auth/settings` address redirects to the Preferences section in Scholar Profile.

## Upgrade an existing database in MySQL Workbench

1. Open MySQL Workbench and connect to the same MySQL server Athenaeum uses, with an account permitted to change the database schema.
2. If migration 010 is pending, use **File → Open SQL Script** to open `database/migrations/010_agora.sql`. Check that the connection is the intended one, then click the toolbar lightning bolt to execute the entire script. The local inspection during this restoration found the four Agora tables absent.
3. Open `database/migrations/011_scholar_profile.sql` the same way and execute the whole script. It adds nullable `users.full_name`. Existing names and credentials keep their previous values and each learner can supply a full name later.
4. From the repository root, with the application environment active, run `python -m scripts.check_database`. Then sign in and open **My Profile**. A fresh installation already includes the change in `database/schema.sql`.

## Account changes

Full name is separate from the display name shown in the workspace and from the username used for sign-in. To change the username, email, or password, enter the current password. The new password follows the same validation and hashing rules used for registration. Username, email, and password changes revoke remembered devices and invalidate older signed sessions. Sessions created before this release may require one fresh sign-in.

The profile forms target the signed-in learner. They use CSRF tokens and keep password inputs out of the rendered response. The Preferences section links to the existing timezone, classification and Agora settings and includes remembered-device revocation.
