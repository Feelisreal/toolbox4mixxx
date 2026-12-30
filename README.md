# Toolbox4Mixxx

**Get your Mixxx preparation ready for the big stage.**

Toolbox4Mixxx turns your Mixxx library and preparation into a Rekordbox-ready setup. Export to Rekordbox XML, take your preparation into the club, and write the final USB from Rekordbox — because Rekordbox changes its USB mechanism frequently. Then play it on AlphaTheta/Pioneer gear.

**Your setup on every device.** Back up and restore your Mixxx database and settings to use the same setup on different devices.

> Point the music directory to a cloud-synced folder that is synced to the same path on every device.

Toolbox4Mixxx is a local, standalone web app for Windows. The interface follows your browser language (German or English) and can be switched in Settings.

![Toolbox4Mixxx dashboard](docs/screenshots/dashboard.png)

## Quick start

1. Download `Toolbox4Mixxx-0.10.0-windows-x64.zip` from the [latest release](https://github.com/Feelisreal/toolbox4mixxx/releases/latest) and unpack the **whole** folder.
2. Start `Toolbox4Mixxx.exe`.
3. Connect your Mixxx database on first start.
4. Under **Rekordbox**, export your collection to Rekordbox XML.
5. Open the XML in Rekordbox, finalise the set there, and write the USB from Rekordbox.
6. Under **Sync**, back up your database and settings into a sync folder and restore them on another device.

## What it does

- **Rekordbox bridge:** export tracks, beatgrids, hotcues, playlists and crates to Rekordbox XML, and bring changes back into Mixxx.
- **Live:** current Mixxx track plus next-track suggestions from your history and `[Setlist]` playlists.
- **Insights:** Library Insights for your collection and Playcount Insights for your history and play counts.
- **Sync and backup:** database, waveform analysis, Mixxx settings, portable Toolbox4Mixxx settings, audio configuration, samplers, controller mappings and effect presets.
- **Backup safety:** every write to Mixxx data asks for confirmation and creates a backup first. Mixxx must be closed.

## Special functions

Two optional tools live under **Settings → Special functions**. **Library maintenance** cleans up years, album titles, genre spellings and recently added values. **Genre crates** lets you mark main genres, subordinate any genre (including another main genre) to a main genre, and synchronise Mixxx crates from that selection. Genre crates are on by default.

## Notes

- Toolbox4Mixxx only reads the Mixxx database until you confirm a write action.
- The app is local: no account, no telemetry, no external cover service. Only the folder you choose for Sync can be moved by your own cloud or file sync.
- Cover art is read locally from embedded tags or Mixxx cover files.
- The UI is German/English; the README is English.

## Disclaimer and license

Toolbox4Mixxx is an independent community tool. It is not affiliated with Mixxx, AlphaTheta or Rekordbox. Rekordbox is a product of AlphaTheta Corporation.

This is a vibecoding project: most of the code is AI-generated and comes without warranty. Use it at your own risk and keep backups of your Mixxx and Rekordbox data.

Toolbox4Mixxx is licensed under the **GPL-3.0**. See [LICENSE](LICENSE), [DISCLAIMER.md](DISCLAIMER.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
