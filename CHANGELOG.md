# Changelog

All notable changes to this project will be documented in this file.

## Unreleased

### Release checklist

- [ ] Verify `SECRET_KEY` is configured in deployment.
- [ ] Confirm no uploaded episodes, artwork, or database files are included in release artifacts.
- [ ] Run CI and ensure all checks pass.
- [ ] Update version tag and release notes.

### Added

- Podcast channel management with episode upload and RSS feed generation.
- Google OAuth authentication via authlib.
- Audio metadata extraction from MP3, M4A, and AAC files using mutagen.
- iTunes-compatible RSS feeds with enclosure tags, artwork, and RFC 2822 dates.
- Drag-and-drop episode upload with embedded artwork extraction.
- Public podcast directory with RSS feed links.
- Admin dashboard for channel and episode management.
