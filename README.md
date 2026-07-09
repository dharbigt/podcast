# BlorfCast

A lightweight, minimal podcast management platform built with Flask. Create, manage, and distribute podcasts with automatic metadata extraction and RSS feed generation.

## Features

- **Google OAuth Integration** - Secure authentication via Google accounts
- **Podcast Management** - Create and manage multiple podcast channels
- **Episode Upload** - Drag-and-drop audio file upload with automatic metadata extraction
- **Metadata Extraction** - Automatically extract podcast metadata from MP3, M4A, and AAC files using mutagen:
  - Title, author, category, description, keywords
  - Duration and publication date
  - Embedded artwork
- **RSS Feed Generation** - Full iTunes-compatible RSS feeds with:
  - Enclosure tags for episode audio files
  - Proper RFC 2822 date formatting
  - Channel artwork support
  - Episode descriptions with publication dates
- **Episode Management** - Edit or delete episodes with automatic file cleanup
- **Public Directory** - Public listing of all podcasts with RSS feed links
- **Admin Dashboard** - Manage channels and episodes

| Main Podcast Index | Podcast Index | Edit Podcast |
|:---:|:---:|:---:|
| ![Main Podcast Index](app/static/screenshots/ss1.png) | ![Podcast Index](app/static/screenshots/ss2.png) | ![Edit Podcast](app/static/screenshots/ss3.png) |

## Tech Stack

- **Framework**: Flask 3.0.0
- **Database**: SQLite with SQLAlchemy ORM
- **Authentication**: Google OAuth via authlib
- **Audio Processing**: mutagen (ID3v2, MP4)
- **Deployment**: Apache mod_wsgi

## Setup

### Requirements

- Python 3.12+
- Virtual environment

### Installation

```bash
# Create virtual environment
python3 -m venv geo
source geo/bin/activate

# Install dependencies
pip install -r requirements.txt

# Configure environment
cp .env.example .env
# Edit .env with your Google OAuth credentials and configuration
```

### Configuration

Set these environment variables in `.env`:

```
GOOGLE_CLIENT_ID=<your-google-client-id>
GOOGLE_CLIENT_SECRET=<your-google-client-secret>
GOOGLE_REDIRECT_URI=https://your-domain.com/authorize/google
SECRET_KEY=<your-secret-key>
APP_NAME=BlorfCast
DOCROOT=/path/to/podcast.dev.palodes.com
```

### Running

**Development:**
```bash
python run.py
```

**Production:**
```
# Via Apache mod_wsgi (see index.wsgi)
```

## Usage

1. **Create a Podcast**: Navigate to `/admin`, upload an audio file with metadata
2. **Upload Episodes**: Add episodes to your podcast with drag-and-drop upload
3. **Share RSS Feed**: Each podcast gets a unique RSS feed at `/channel/<channel_id>`
4. **Subscribe**: Share the RSS feed URL with podcast platforms (Apple Podcasts, Spotify, etc)

## Project Structure

```
app/
  __init__.py       # App factory, Flask setup
  config.py         # Configuration management
  models.py         # SQLAlchemy ORM models
  routes.py         # All API and view routes
  oauth.py          # Google OAuth setup
  static/
    episodes/       # Uploaded episode audio files
    artwork/        # Extracted podcast artwork
  templates/
    index.html      # Public podcast directory
    admin.html      # Channel management
    channel_admin.html  # Episode management
    channel.xml     # RSS feed template
```

## API Endpoints

- `GET /` - Public podcast directory
- `GET /admin` - Admin dashboard
- `GET /admin/channel/<id>` - Channel detail/episode management
- `POST /api/create-channel` - Create new podcast channel
- `POST /api/upload-episode` - Upload episode file
- `POST /api/create-episode` - Save episode metadata
- `POST /api/update-episode` - Edit episode
- `POST /api/delete-episode` - Delete episode
- `GET /channel/<id>` - RSS feed for podcast

## License

GNU General Public License v3.0 or later — see [COPYING](COPYING).
