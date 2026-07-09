from flask import Blueprint, render_template, redirect, url_for, request, Response, jsonify, current_app
from flask_login import login_user, logout_user, current_user
from app.oauth import oauth
from app.models import User, PodcastChannel, PodcastItem
from app import db
import os
from werkzeug.utils import secure_filename
import hashlib
import secrets

main_bp = Blueprint('main', __name__)

# Temporary file storage for uploads
UPLOAD_FOLDER = '/tmp/podcast_uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)


def generate_channel_id():
    """Generate a unique channel ID using hash subsegment"""
    # Create a random token and use first 8 chars of its hash
    random_token = secrets.token_hex(16)
    hash_id = hashlib.sha256(random_token.encode()).hexdigest()[:12]
    return f"ch_{hash_id}"


def cleanup_orphaned_files():
    """Delete any files in static/ that don't match an episode's ID"""
    import sys
    
    try:
        static_dirs = [
            os.path.join(current_app.config['DOCROOT'], 'app/static', 'episodes'),
            os.path.join(current_app.config['DOCROOT'], 'app/static', 'artwork')
        ]
        
        # Get all episode IDs from database
        episodes = PodcastItem.query.all()
        valid_ids = set(ep.podcast_item for ep in episodes)
        
        for static_dir in static_dirs:
            if not os.path.exists(static_dir):
                continue
            
            for filename in os.listdir(static_dir):
                filepath = os.path.join(static_dir, filename)
                if not os.path.isfile(filepath):
                    continue
                
                # Extract base filename without extension
                base_filename = os.path.splitext(filename)[0]
                
                # Never delete channel images (ch_*) - they are tied to channels, not episodes
                if base_filename.startswith('ch_'):
                    continue
                
                # Check if this file's ID exists in database
                if base_filename not in valid_ids:
                    try:
                        os.remove(filepath)
                        print(f"[cleanup_orphaned_files] Deleted orphaned file: {filepath}", file=sys.stderr)
                    except Exception as e:
                        print(f"[cleanup_orphaned_files] Error deleting {filepath}: {e}", file=sys.stderr)
    except Exception as e:
        print(f"[cleanup_orphaned_files] Error during cleanup: {e}", file=sys.stderr)


@main_bp.route('/')
def index():
    """Home page - show all public channels"""
    if current_user.is_authenticated:
        return redirect(url_for('main.admin'))
    # Get all channels to display on landing page
    channels = PodcastChannel.query.all()
    return render_template('index.html', channels=channels)


@main_bp.route('/login/google')
def login_google():
    """Redirect to Google for login"""
    redirect_uri = url_for('main.authorize_google', _external=True)
    return oauth.google.authorize_redirect(redirect_uri)


@main_bp.route('/authorize/google')
def authorize_google():
    """Handle Google OAuth callback"""
    token = oauth.google.authorize_access_token()
    user_info = token.get('userinfo')
    
    if not user_info:
        return redirect(url_for('main.index'))
    
    # Find or create user
    user = User.query.filter_by(google_id=user_info.get('sub')).first()
    
    if user:
        # Update user info
        user.email = user_info.get('email')
        user.name = user_info.get('name')
        user.picture_url = user_info.get('picture')
    else:
        # Check if this is the first user
        is_first_user = User.query.count() == 0
        
        # Create new user
        user = User(
            google_id=user_info.get('sub'),
            email=user_info.get('email'),
            name=user_info.get('name'),
            picture_url=user_info.get('picture'),
            is_admin=is_first_user  # First user gets admin privileges
        )
        db.session.add(user)
    
    db.session.commit()
    login_user(user)
    
    return redirect(url_for('main.admin'))


@main_bp.route('/admin')
def admin():
    """Admin page (protected route)"""
    if not current_user.is_authenticated:
        return redirect(url_for('main.index'))
    channels = PodcastChannel.query.all()
    return render_template('admin.html', user=current_user, channels=channels)


@main_bp.route('/logout')
def logout():
    """Logout user"""
    logout_user()
    return redirect(url_for('main.index'))


@main_bp.route('/api/create-channel', methods=['POST'])
def create_channel():
    """Create a new podcast channel from form submission"""
    if not current_user.is_authenticated or not current_user.is_admin:
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        
        # Validate required fields
        if not data.get('podcast_channel') or not data.get('title'):
            return jsonify({'error': 'Channel ID and Title are required'}), 400
        
        # Check if channel ID already exists
        existing = PodcastChannel.query.filter_by(podcast_channel=data['podcast_channel']).first()
        if existing:
            return jsonify({'error': 'Channel ID already exists'}), 409
        
        # Create new channel
        channel = PodcastChannel(
            podcast_channel=data['podcast_channel'],
            user=current_user.email,
            title=data.get('title', ''),
            description=data.get('description', ''),
            language=data.get('language', 'en'),
            copyright=data.get('copyright', ''),
            author=data.get('author', ''),
            authorEmail=data.get('authorEmail', ''),
            subtitle=data.get('subtitle', ''),
            summary=data.get('summary', ''),
            category=data.get('category', '')
        )
        
        db.session.add(channel)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': f'Channel created successfully',
            'channel_id': channel.podcast_channel,
            'channel_url': f'/channel/{channel.podcast_channel}'
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Error creating channel: {str(e)}'}), 500


@main_bp.route('/api/upload-episode', methods=['POST'])
def upload_episode():
    """Upload and extract metadata from episode audio file"""
    if not current_user.is_authenticated:
        return jsonify({'error': 'Unauthorized'}), 403
    
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    channel_id = request.form.get('channel_id')
    
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    if not channel_id:
        return jsonify({'error': 'Channel ID required'}), 400
    
    # Verify channel exists and user has access
    channel = PodcastChannel.query.filter_by(podcast_channel=channel_id).first()
    if not channel:
        return jsonify({'error': 'Channel not found'}), 404
    
    # Generate unique episode ID
    episode_id = generate_channel_id().replace('ch_', 'ep_')
    
    # Get file extension
    file_ext = os.path.splitext(file.filename)[1].lower()
    
    # Create static episodes directory if it doesn't exist
    episodes_dir = os.path.join(current_app.config['DOCROOT'], 'app/static', 'episodes')
    os.makedirs(episodes_dir, exist_ok=True)
    
    # Save file with episode ID as name
    filename = f"{episode_id}{file_ext}"
    filepath = os.path.join(episodes_dir, filename)
    file.save(filepath)
    
    try:
        # Extract metadata (passing channel and episode IDs for artwork handling)
        metadata = extract_audio_metadata(filepath, channel_id, episode_id)
        metadata['podcast_item'] = episode_id
        metadata['podcast_channel'] = channel_id
        return jsonify(metadata)
    except Exception as e:
        return jsonify({'error': f'Error processing file: {str(e)}'}), 500
    finally:
        # Don't delete - we want to keep the file
        pass


@main_bp.route('/api/create-episode', methods=['POST'])
def create_episode():
    """Create a new podcast episode from form submission"""
    if not current_user.is_authenticated:
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        
        # Validate required fields
        if not data.get('podcast_item') or not data.get('title'):
            return jsonify({'error': 'Episode ID and Title are required'}), 400
        
        # Check if episode already exists
        existing = PodcastItem.query.filter_by(podcast_item=data['podcast_item']).first()
        if existing:
            return jsonify({'error': 'Episode already exists'}), 409
        
        # Get current timestamp (Unix timestamp)
        import time
        current_time = int(time.time())
        
        # Use pubDate from metadata if available, otherwise use current time
        pub_date = data.get('pubDate', 0) or current_time
        
        # Create new episode
        episode = PodcastItem(
            podcast_item=data['podcast_item'],
            podcast_channel=data['podcast_channel'],
            user=current_user.email,
            title=data.get('title', ''),
            description=data.get('description', ''),
            author=data.get('author', ''),
            category=data.get('category', ''),
            subtitle=data.get('subtitle', ''),
            summary=data.get('summary', ''),
            duration=data.get('duration', 0),
            keywords=data.get('keywords', ''),
            pubDate=pub_date
        )
        
        db.session.add(episode)
        db.session.commit()
        
        # Clean up any orphaned files after successful creation
        cleanup_orphaned_files()
        
        return jsonify({
            'success': True,
            'message': f'Episode created successfully',
            'episode_id': episode.podcast_item
        }), 201
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Error creating episode: {str(e)}'}), 500


@main_bp.route('/api/update-episode', methods=['POST'])
def update_episode():
    """Update an existing podcast episode"""
    if not current_user.is_authenticated:
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        podcast_item = data.get('podcast_item')
        
        if not podcast_item:
            return jsonify({'error': 'Episode ID required'}), 400
        
        # Find episode
        episode = PodcastItem.query.filter_by(podcast_item=podcast_item).first()
        if not episode:
            return jsonify({'error': 'Episode not found'}), 404
        
        # Update editable fields
        episode.title = data.get('title', episode.title)
        episode.description = data.get('description', episode.description)
        episode.author = data.get('author', episode.author)
        episode.category = data.get('category', episode.category)
        episode.subtitle = data.get('subtitle', episode.subtitle)
        episode.summary = data.get('summary', episode.summary)
        episode.keywords = data.get('keywords', episode.keywords)
        if data.get('pubDate') is not None:
            episode.pubDate = data['pubDate']
        # Don't update duration - it's read-only
        # Don't update podcast_item - it's the ID
        
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Episode updated successfully'
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Error updating episode: {str(e)}'}), 500


@main_bp.route('/api/delete-episode', methods=['POST'])
def delete_episode():
    """Delete a podcast episode"""
    if not current_user.is_authenticated:
        return jsonify({'error': 'Unauthorized'}), 403
    
    try:
        data = request.get_json()
        podcast_item = data.get('podcast_item')
        
        if not podcast_item:
            return jsonify({'error': 'Episode ID required'}), 400
        
        # Find episode
        episode = PodcastItem.query.filter_by(podcast_item=podcast_item).first()
        if not episode:
            return jsonify({'error': 'Episode not found'}), 404
        
        # Delete associated files
        import sys
        episodes_dir = os.path.join(current_app.config['DOCROOT'], 'app/static', 'episodes')
        artwork_dir = os.path.join(current_app.config['DOCROOT'], 'app/static', 'artwork')
        
        for dir_path in [episodes_dir, artwork_dir]:
            if os.path.exists(dir_path):
                for filename in os.listdir(dir_path):
                    if filename.startswith(podcast_item):
                        try:
                            file_path = os.path.join(dir_path, filename)
                            os.remove(file_path)
                            print(f"[delete_episode] Deleted {file_path}", file=sys.stderr)
                        except Exception as e:
                            print(f"[delete_episode] Error deleting file: {e}", file=sys.stderr)
        
        # Delete database record
        db.session.delete(episode)
        db.session.commit()
        
        return jsonify({
            'success': True,
            'message': 'Episode deleted successfully'
        }), 200
        
    except Exception as e:
        db.session.rollback()
        return jsonify({'error': f'Error deleting episode: {str(e)}'}), 500


@main_bp.route('/admin/channel/<channel_id>', methods=['GET', 'POST'])
def channel_admin(channel_id):
    """View and edit a podcast channel"""
    if not current_user.is_authenticated:
        return redirect(url_for('main.index'))
    
    channel = PodcastChannel.query.filter_by(podcast_channel=channel_id).first_or_404()
    
    if request.method == 'POST':
        if not current_user.is_admin:
            return jsonify({'error': 'Unauthorized'}), 403
        
        # Update channel fields
        channel.title = request.form.get('title', channel.title)
        channel.description = request.form.get('description', channel.description)
        channel.author = request.form.get('author', channel.author)
        channel.authorEmail = request.form.get('authorEmail', channel.authorEmail)
        channel.language = request.form.get('language', channel.language)
        channel.category = request.form.get('category', channel.category)
        channel.subtitle = request.form.get('subtitle', channel.subtitle)
        channel.summary = request.form.get('summary', channel.summary)
        channel.copyright = request.form.get('copyright', channel.copyright)
        
        db.session.commit()
        return redirect(url_for('main.channel_admin', channel_id=channel_id))
    
    items = PodcastItem.query.filter_by(podcast_channel=channel_id).order_by(PodcastItem.pubDate.asc()).all()
    return render_template('channel_admin.html', user=current_user, channel=channel, items=items)


@main_bp.route('/api/extract-metadata', methods=['POST'])
def extract_metadata():
    """Extract ID3 metadata from uploaded audio file"""
    if not current_user.is_authenticated or not current_user.is_admin:
        return jsonify({'error': 'Unauthorized'}), 403
    
    if 'file' not in request.files:
        return jsonify({'error': 'No file provided'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    # Save file temporarily
    filename = secure_filename(file.filename)
    filepath = os.path.join(UPLOAD_FOLDER, filename)
    file.save(filepath)
    
    try:
        # Extract metadata using mutagen
        metadata = extract_audio_metadata(filepath)
        return jsonify(metadata)
    except Exception as e:
        return jsonify({'error': f'Error processing file: {str(e)}'}), 500
    finally:
        # Clean up temp file
        try:
            os.remove(filepath)
        except:
            pass


def extract_audio_metadata(filepath, channel_id=None, episode_id=None):
    """Extract ID3 metadata from audio file"""
    import sys
    from mutagen.wave import WAVE
    
    filename = os.path.basename(filepath)
    metadata = {
        'podcast_channel': generate_channel_id(),  # Generate unique ID server-side
        'title': '',
        'author': '',
        'category': '',
        'comments': '',
        'copyright': '',
        'description': '',
        'subtitle': '',  # Will be left blank, not populated from file
        'duration': 0,
        'keywords': '',
        'artwork_path': '',  # Path to extracted artwork
        'pubDate': 0  # Unix timestamp from metadata or current time
    }
    
    print(f"[extract_audio_metadata] Processing file: {filepath}", file=sys.stderr)
    print(f"[extract_audio_metadata] File exists: {os.path.exists(filepath)}", file=sys.stderr)
    
    try:
        # Try MP3 (ID3v2)
        if filepath.lower().endswith('.mp3'):
            print(f"[extract_audio_metadata] Detected MP3 file", file=sys.stderr)
            try:
                from mutagen.id3 import ID3
                audio = ID3(filepath)
                
                # Get title from TIT2, fall back to TALB (album)
                metadata['title'] = str(audio.get('TIT2', '')).strip() or str(audio.get('TALB', '')).strip() or ''
                metadata['author'] = str(audio.get('TPE1', '')).strip() or ''  # Artist
                metadata['category'] = str(audio.get('TCON', '')).strip() or ''  # Genre
                metadata['description'] = str(audio.get('TIT3', '')).strip() or ''  # Subtitle
                metadata['summary'] = metadata['description']  # Copy description to summary
                metadata['keywords'] = str(audio.get('TOFN', '')).strip() or ''  # Original filename
                metadata['copyright'] = str(audio.get('TCOP', '')).strip() or ''
                
                # Get duration from mutagen (in seconds)
                from mutagen.mp3 import MP3
                mp3_audio = MP3(filepath)
                metadata['duration'] = int(mp3_audio.info.length)
                
                # Extract artwork if present
                try:
                    from mutagen.id3 import APIC
                    for tag in audio.getall('APIC'):
                        if isinstance(tag, APIC):
                            artwork_path = extract_artwork(filepath, tag.data, 'mp3', channel_id, episode_id)
                            if artwork_path:
                                metadata['artwork_path'] = artwork_path
                            break
                except:
                    pass
                
                print(f"[extract_audio_metadata] MP3 extraction successful", file=sys.stderr)
            except Exception as e:
                print(f"[extract_audio_metadata] MP3 extraction error: {e}", file=sys.stderr)
                pass
        
        # Try MP4 (M4A, AAC)
        elif filepath.lower().endswith(('.m4a', '.aac')):
            print(f"[extract_audio_metadata] Detected MP4 file", file=sys.stderr)
            try:
                from mutagen.mp4 import MP4
                audio = MP4(filepath)
                print(f"[extract_audio_metadata] MP4 tags available: {list(audio.keys())}", file=sys.stderr)
                
                # Pull title from '©nam' (track name)
                metadata['title'] = audio.get('©nam', [''])[0] if audio.get('©nam') else ''
                # Artist
                metadata['author'] = audio.get('©ART', [''])[0] if audio.get('©ART') else ''
                # Genre becomes category
                metadata['category'] = audio.get('©gen', [''])[0] if audio.get('©gen') else ''
                # Description/comments
                metadata['description'] = audio.get('©cmt', [''])[0] if audio.get('©cmt') else ''
                metadata['summary'] = metadata['description']  # Copy description to summary
                # Keywords from grouping tag
                metadata['keywords'] = audio.get('©grp', [''])[0] if audio.get('©grp') else ''
                # Copyright
                metadata['copyright'] = audio.get('cprt', [''])[0] if audio.get('cprt') else ''
                
                # Get duration from mutagen (in seconds)
                metadata['duration'] = int(audio.info.length)
                
                # Extract date from '©day' tag and convert to Unix timestamp
                date_str = audio.get('©day', [''])[0] if audio.get('©day') else ''
                if date_str:
                    try:
                        from datetime import datetime
                        # Try to parse various date formats
                        # Common formats: "YYYY", "YYYY-MM-DD", "YYYY-MM-DDTHH:MM:SSZ"
                        for fmt in ['%Y-%m-%dT%H:%M:%SZ', '%Y-%m-%d', '%Y']:
                            try:
                                dt = datetime.strptime(date_str, fmt)
                                metadata['pubDate'] = int(dt.timestamp())
                                print(f"[extract_audio_metadata] Parsed date {date_str} to timestamp {metadata['pubDate']}", file=sys.stderr)
                                break
                            except ValueError:
                                continue
                    except Exception as e:
                        print(f"[extract_audio_metadata] Error parsing date {date_str}: {e}", file=sys.stderr)
                
                # Extract artwork if present
                try:
                    if 'covr' in audio:
                        artwork_atoms = audio['covr']
                        print(f"[extract_audio_metadata] Found covr atom with {len(artwork_atoms)} images", file=sys.stderr)
                        if artwork_atoms:
                            # Get the first image
                            artwork_atom = artwork_atoms[0]
                            print(f"[extract_audio_metadata] Artwork atom type: {type(artwork_atom)}, size: {len(artwork_atom) if hasattr(artwork_atom, '__len__') else 'unknown'}", file=sys.stderr)
                            artwork_path = extract_artwork(filepath, artwork_atom, 'mp4', channel_id, episode_id)
                            if artwork_path:
                                metadata['artwork_path'] = artwork_path
                    else:
                        print(f"[extract_audio_metadata] No covr tag found in MP4 tags: {list(audio.keys())}", file=sys.stderr)
                except Exception as e:
                    print(f"[extract_audio_metadata] Error extracting MP4 artwork: {e}", file=sys.stderr)
                    import traceback
                    traceback.print_exc(file=sys.stderr)
                
                print(f"[extract_audio_metadata] MP4 extraction successful: {metadata}", file=sys.stderr)
            except Exception as e:
                print(f"[extract_audio_metadata] MP4 extraction error: {e}", file=sys.stderr)
                import traceback
                traceback.print_exc(file=sys.stderr)
                pass
        else:
            print(f"[extract_audio_metadata] Unknown file type: {filepath}", file=sys.stderr)
    except Exception as e:
        print(f"[extract_audio_metadata] Outer exception: {e}", file=sys.stderr)
        pass
    
    print(f"[extract_audio_metadata] Final metadata: {metadata}", file=sys.stderr)
    return metadata


def extract_artwork(filepath, artwork_data, file_type, channel_id=None, episode_id=None):
    """Extract artwork from audio file and save to disk"""
    import sys
    try:
        # Generate artwork path based on episode ID (from filepath)
        base_filename = os.path.splitext(os.path.basename(filepath))[0]
        artwork_dir = os.path.join(current_app.config['DOCROOT'], 'app/static', 'artwork')
        os.makedirs(artwork_dir, exist_ok=True)
        
        # Handle artwork_data - it might be bytes directly or need extraction
        if hasattr(artwork_data, '__len__'):
            # It's already bytes
            data_to_write = artwork_data
        else:
            print(f"[extract_artwork] Unexpected artwork_data type: {type(artwork_data)}", file=sys.stderr)
            return None
        
        # Determine file extension based on artwork data
        # Try to detect format from magic bytes
        ext = 'jpg'  # Default to jpg
        if data_to_write.startswith(b'\x89PNG'):
            ext = 'png'
        elif data_to_write.startswith(b'\xff\xd8\xff'):
            ext = 'jpg'
        elif data_to_write.startswith(b'GIF'):
            ext = 'gif'
        
        # Save episode artwork
        artwork_path = os.path.join(artwork_dir, f"{base_filename}.{ext}")
        with open(artwork_path, 'wb') as f:
            f.write(data_to_write)
        
        print(f"[extract_artwork] Saved episode artwork to {artwork_path} ({len(data_to_write)} bytes)", file=sys.stderr)
        
        # Also save as channel image if channel_id is provided
        if channel_id:
            channel_artwork_path = os.path.join(artwork_dir, f"{channel_id}.{ext}")
            with open(channel_artwork_path, 'wb') as f:
                f.write(data_to_write)
            print(f"[extract_artwork] Saved channel artwork to {channel_artwork_path} ({len(data_to_write)} bytes)", file=sys.stderr)
        
        return f"/static/artwork/{base_filename}.{ext}"
    except Exception as e:
        print(f"[extract_artwork] Error saving artwork: {e}", file=sys.stderr)
        import traceback
        traceback.print_exc(file=sys.stderr)
        return None

def format_date_with_ordinal(date_obj):
    """Format date as 'Monday, January 5th, 2026'"""
    day = date_obj.day
    month = date_obj.strftime('%B')
    weekday = date_obj.strftime('%A')
    year = date_obj.year
    
    # Determine ordinal suffix
    if 10 <= day % 100 <= 20:
        suffix = 'th'
    else:
        suffix = {1: 'st', 2: 'nd', 3: 'rd'}.get(day % 10, 'th')
    
    return f"{weekday}, {month} {day}{suffix}, {year}"


@main_bp.route('/channel/<channel_id>')
def channel_rss(channel_id):
    """Generate RSS feed for a podcast channel"""
    from datetime import datetime
    
    channel = PodcastChannel.query.filter_by(podcast_channel=channel_id).first_or_404()
    items = PodcastItem.query.filter_by(podcast_channel=channel_id).order_by(PodcastItem.pubDate.asc()).all()
       
    # Look for channel artwork
    artwork_dir = os.path.join(current_app.config['DOCROOT'], 'app/static', 'artwork')
    channel_image_url = None
    if os.path.exists(artwork_dir):
        for filename in os.listdir(artwork_dir):
            if filename.startswith(channel_id + '.'):
                # Found channel artwork
                ext = os.path.splitext(filename)[1].lstrip('.')
                channel_image_url = f"{request.host_url.rstrip('/')}/static/artwork/{channel_id}.{ext}"
                break
    
    # Add file info to each item for enclosure tags
    for item in items:
        # Try to find the audio file and get its size
        episodes_dir = os.path.join(current_app.config['DOCROOT'], 'app/static', 'episodes')
        file_size = 0
        file_ext = 'mp3'
        
        # Search for file matching podcast_item ID
        if os.path.exists(episodes_dir):
            for filename in os.listdir(episodes_dir):
                if filename.startswith(item.podcast_item):
                    file_path = os.path.join(episodes_dir, filename)
                    try:
                        file_size = os.path.getsize(file_path)
                        # Get file extension for MIME type
                        _, ext = os.path.splitext(filename)
                        file_ext = ext.lstrip('.')
                    except:
                        pass
                    break
        
        # Add computed properties to item object - use absolute URL for enclosure
        from urllib.parse import urljoin
        item.file_url = f"{request.host_url.rstrip('/')}/static/episodes/{item.podcast_item}.{file_ext}" if file_size > 0 else ""
        item.file_size = file_size
        item.file_ext = file_ext
        
        # Look for episode artwork
        item.image_url = None
        if os.path.exists(artwork_dir):
            for filename in os.listdir(artwork_dir):
                if filename.startswith(item.podcast_item + '.'):
                    # Found episode artwork
                    ext = os.path.splitext(filename)[1].lstrip('.')
                    item.image_url = f"{request.host_url.rstrip('/')}/static/artwork/{item.podcast_item}.{ext}"
                    break
        
        # Convert Unix timestamp to RFC 2822 format for RSS
        if item.pubDate:
            date_obj = datetime.fromtimestamp(item.pubDate)
            # Format: "Mon, 05 Jan 2026 12:00:00 +0000"
            item.pubDate_rfc2822 = date_obj.strftime('%a, %d %b %Y %H:%M:%S +0000')
    
    # Render the RSS template
    rss_content = render_template('channel.xml', channel=channel, items=items, channel_image_url=channel_image_url)
    
    # Return with proper RSS content type
    return Response(rss_content, mimetype='application/rss+xml')
