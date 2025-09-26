# app.py - Custom YouTube API without yt-dlp
from flask import Flask, request, jsonify
from flask_cors import CORS
import requests
import re
import json
import urllib.parse
import os
from functools import wraps
import logging
import base64
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

# Configuration
API_KEY = "AAYUSEXDOWNLOADER"
MAX_DURATION = 3600

class YouTubeExtractor:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7',
            'Accept-Language': 'en-US,en;q=0.9',
            'Accept-Encoding': 'gzip, deflate, br',
            'DNT': '1',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1',
            'Sec-Fetch-Dest': 'document',
            'Sec-Fetch-Mode': 'navigate',
            'Sec-Fetch-Site': 'none',
            'Sec-Fetch-User': '?1',
            'Cache-Control': 'max-age=0'
        })
    
    def extract_video_id(self, url):
        """Extract YouTube video ID from URL"""
        patterns = [
            r'(?:youtube\.com/watch\?v=|youtu\.be/|youtube\.com/embed/)([^&\n?#]+)',
            r'youtube\.com/v/([^&\n?#]+)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)
        return None
    
    def get_video_page(self, video_id):
        """Get YouTube video page HTML"""
        url = f"https://www.youtube.com/watch?v={video_id}"
        
        try:
            response = self.session.get(url, timeout=15)
            response.raise_for_status()
            return response.text
        except Exception as e:
            raise Exception(f"Failed to fetch video page: {str(e)}")
    
    def extract_player_response(self, html):
        """Extract ytInitialPlayerResponse from HTML"""
        patterns = [
            r'var ytInitialPlayerResponse = ({.+?});',
            r'"ytInitialPlayerResponse":({.+?}),"',
            r'ytInitialPlayerResponse":\s*({.+?})\s*[,}]'
        ]
        
        for pattern in patterns:
            match = re.search(pattern, html)
            if match:
                try:
                    return json.loads(match.group(1))
                except json.JSONDecodeError:
                    continue
        
        raise Exception("Could not extract player response from page")
    
    def extract_video_info(self, player_response):
        """Extract video information from player response"""
        try:
            video_details = player_response.get('videoDetails', {})
            microformat = player_response.get('microformat', {}).get('playerMicroformatRenderer', {})
            
            return {
                'id': video_details.get('videoId'),
                'title': video_details.get('title'),
                'description': video_details.get('shortDescription', ''),
                'duration': int(video_details.get('lengthSeconds', 0)),
                'view_count': int(video_details.get('viewCount', 0)),
                'author': video_details.get('author'),
                'channel_id': video_details.get('channelId'),
                'keywords': video_details.get('keywords', []),
                'thumbnail': f"https://i.ytimg.com/vi/{video_details.get('videoId')}/maxresdefault.jpg",
                'upload_date': microformat.get('uploadDate'),
                'category': microformat.get('category'),
                'is_live': video_details.get('isLiveContent', False)
            }
        except Exception as e:
            raise Exception(f"Failed to extract video info: {str(e)}")
    
    def decode_signature(self, s, player_url):
        """Decode YouTube signature (simplified version)"""
        # This is a simplified signature decoder
        # YouTube's signature algorithm changes frequently
        # For production use, you'd need a more robust implementation
        try:
            # Basic transformations that YouTube commonly uses
            a = list(s)
            
            # Reverse
            a.reverse()
            
            # Swap first and last
            if len(a) > 1:
                a[0], a[-1] = a[-1], a[0]
            
            # Remove first character
            if len(a) > 0:
                a = a[1:]
            
            return ''.join(a)
        except:
            return s  # Return original if decoding fails
    
    def extract_formats(self, player_response, html_content):
        """Extract video formats from player response"""
        try:
            streaming_data = player_response.get('streamingData', {})
            formats = []
            
            # Get regular formats (video + audio)
            regular_formats = streaming_data.get('formats', [])
            
            for fmt in regular_formats:
                if 'url' in fmt:
                    format_info = {
                        'itag': fmt.get('itag'),
                        'url': fmt['url'],
                        'mime_type': fmt.get('mimeType', ''),
                        'quality': fmt.get('qualityLabel', fmt.get('quality', 'unknown')),
                        'has_video': True,
                        'has_audio': True,
                        'ext': self.get_extension_from_mime(fmt.get('mimeType', '')),
                        'filesize': fmt.get('contentLength'),
                        'fps': fmt.get('fps'),
                        'width': fmt.get('width'),
                        'height': fmt.get('height'),
                        'bitrate': fmt.get('bitrate')
                    }
                    formats.append(format_info)
            
            # Get adaptive formats (video only or audio only)
            adaptive_formats = streaming_data.get('adaptiveFormats', [])
            
            for fmt in adaptive_formats:
                if 'url' in fmt:
                    mime_type = fmt.get('mimeType', '')
                    is_video = 'video' in mime_type
                    is_audio = 'audio' in mime_type
                    
                    format_info = {
                        'itag': fmt.get('itag'),
                        'url': fmt['url'],
                        'mime_type': mime_type,
                        'quality': fmt.get('qualityLabel', fmt.get('quality', 'unknown')),
                        'has_video': is_video,
                        'has_audio': is_audio,
                        'ext': self.get_extension_from_mime(mime_type),
                        'filesize': fmt.get('contentLength'),
                        'fps': fmt.get('fps') if is_video else None,
                        'width': fmt.get('width') if is_video else None,
                        'height': fmt.get('height') if is_video else None,
                        'bitrate': fmt.get('bitrate'),
                        'audio_bitrate': fmt.get('averageBitrate') if is_audio else None
                    }
                    formats.append(format_info)
            
            return formats
            
        except Exception as e:
            raise Exception(f"Failed to extract formats: {str(e)}")
    
    def get_extension_from_mime(self, mime_type):
        """Get file extension from MIME type"""
        mime_map = {
            'video/mp4': 'mp4',
            'video/webm': 'webm',
            'audio/mp4': 'm4a',
            'audio/webm': 'webm',
            'audio/mpeg': 'mp3'
        }
        
        for mime, ext in mime_map.items():
            if mime in mime_type:
                return ext
        
        return 'unknown'
    
    def filter_formats(self, formats, format_type='mp4', quality='best'):
        """Filter and sort formats based on requirements"""
        filtered = []
        
        if format_type == 'mp3':
            # For audio, get audio-only formats
            for fmt in formats:
                if fmt['has_audio'] and not fmt['has_video']:
                    filtered.append(fmt)
            # Sort by audio bitrate
            filtered.sort(key=lambda x: x.get('audio_bitrate', 0), reverse=True)
        
        else:
            # For video, prefer formats with both video and audio
            video_formats = [fmt for fmt in formats if fmt['has_video']]
            
            if quality != 'best':
                # Filter by specific quality
                height_map = {
                    '144p': 144, '240p': 240, '360p': 360, 
                    '480p': 480, '720p': 720, '1080p': 1080,
                    '1440p': 1440, '2160p': 2160
                }
                target_height = height_map.get(quality, 720)
                
                # Find closest quality
                video_formats = sorted(video_formats, 
                                     key=lambda x: abs((x.get('height', 0)) - target_height))
            
            else:
                # Sort by quality (height) descending
                video_formats.sort(key=lambda x: x.get('height', 0), reverse=True)
            
            filtered = video_formats
        
        return filtered
    
    def extract_video_data(self, url):
        """Main method to extract video data"""
        try:
            # Extract video ID
            video_id = self.extract_video_id(url)
            if not video_id:
                raise Exception("Invalid YouTube URL")
            
            # Get video page
            html_content = self.get_video_page(video_id)
            
            # Extract player response
            player_response = self.extract_player_response(html_content)
            
            # Check if video is available
            playability_status = player_response.get('playabilityStatus', {})
            if playability_status.get('status') != 'OK':
                reason = playability_status.get('reason', 'Video unavailable')
                raise Exception(f"Video not available: {reason}")
            
            # Extract video info
            video_info = self.extract_video_info(player_response)
            
            # Check duration limit
            if video_info['duration'] > MAX_DURATION:
                raise Exception(f"Video too long ({video_info['duration']}s). Maximum allowed: {MAX_DURATION}s")
            
            # Extract formats
            formats = self.extract_formats(player_response, html_content)
            
            if not formats:
                raise Exception("No video formats found")
            
            return {
                'video_info': video_info,
                'formats': formats
            }
            
        except Exception as e:
            raise Exception(f"Extraction failed: {str(e)}")

# Initialize extractor
extractor = YouTubeExtractor()

def require_api_key(f):
    """Decorator to require API key authentication"""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        api_key = request.args.get('apikey')
        if not api_key or api_key != API_KEY:
            return jsonify({
                'error': 'Invalid or missing API key',
                'status': 'failed'
            }), 401
        return f(*args, **kwargs)
    return decorated_function

@app.route('/')
def home():
    """API documentation endpoint"""
    return jsonify({
        'service': 'Custom YouTube Downloader API (No yt-dlp)',
        'version': '2.0.0',
        'method': 'Direct HTML parsing',
        'endpoints': {
            'download': '/api/youtube-downloader',
            'info': '/api/video-info'
        },
        'usage': {
            'download': '/api/youtube-downloader?url=YOUTUBE_URL&apikey=YOUR_API_KEY&format=mp4&quality=720p',
            'info': '/api/video-info?url=YOUTUBE_URL&apikey=YOUR_API_KEY'
        },
        'parameters': {
            'url': 'YouTube video URL (required)',
            'apikey': 'API authentication key (required)',
            'format': 'Output format: mp4, mp3, webm (optional, default: mp4)',
            'quality': 'Video quality: 144p, 240p, 360p, 480p, 720p, 1080p, best (optional, default: best)'
        }
    })

@app.route('/api/youtube-downloader', methods=['GET'])
@require_api_key
def youtube_downloader():
    """Main YouTube downloader endpoint using custom extraction"""
    try:
        # Get parameters
        url = request.args.get('url')
        format_type = request.args.get('format', 'mp4').lower()
        quality = request.args.get('quality', 'best').lower()
        
        # Validate URL
        if not url:
            return jsonify({
                'error': 'URL parameter is required',
                'status': 'failed'
            }), 400
        
        # URL decode if needed
        url = urllib.parse.unquote(url)
        
        # Extract video data
        try:
            data = extractor.extract_video_data(url)
        except Exception as e:
            return jsonify({
                'error': str(e),
                'status': 'failed'
            }), 400
        
        video_info = data['video_info']
        all_formats = data['formats']
        
        # Filter formats based on request
        filtered_formats = extractor.filter_formats(all_formats, format_type, quality)
        
        if not filtered_formats:
            return jsonify({
                'error': f'No {format_type} formats found for quality: {quality}',
                'status': 'failed'
            }), 404
        
        # Prepare download links
        download_links = []
        for fmt in filtered_formats[:5]:  # Return top 5 options
            link_info = {
                'format_id': fmt['itag'],
                'url': fmt['url'],
                'ext': fmt['ext'],
                'quality': fmt['quality'],
                'mime_type': fmt['mime_type'],
                'filesize': fmt['filesize'],
                'has_video': fmt['has_video'],
                'has_audio': fmt['has_audio']
            }
            
            if fmt['has_video']:
                link_info.update({
                    'resolution': f"{fmt.get('width', 'N/A')}x{fmt.get('height', 'N/A')}",
                    'fps': fmt.get('fps'),
                    'bitrate': fmt.get('bitrate')
                })
            
            if fmt['has_audio']:
                link_info['audio_bitrate'] = fmt.get('audio_bitrate')
            
            download_links.append(link_info)
        
        response = {
            'status': 'success',
            'extraction_method': 'custom_html_parser',
            'video_info': {
                'id': video_info['id'],
                'title': video_info['title'],
                'author': video_info['author'],
                'channel_id': video_info['channel_id'],
                'duration': video_info['duration'],
                'view_count': video_info['view_count'],
                'description': video_info['description'][:500] + '...' if video_info['description'] else '',
                'thumbnail': video_info['thumbnail'],
                'upload_date': video_info['upload_date'],
                'category': video_info['category'],
                'is_live': video_info['is_live']
            },
            'download_links': download_links,
            'requested_format': format_type,
            'requested_quality': quality,
            'total_formats_available': len(all_formats)
        }
        
        return jsonify(response)
    
    except Exception as e:
        logger.error(f"Error in youtube_downloader: {str(e)}")
        return jsonify({
            'error': f'Failed to process video: {str(e)}',
            'status': 'failed'
        }), 500

@app.route('/api/video-info', methods=['GET'])
@require_api_key
def video_info():
    """Get video information without download links"""
    try:
        url = request.args.get('url')
        
        if not url:
            return jsonify({
                'error': 'URL parameter is required',
                'status': 'failed'
            }), 400
        
        url = urllib.parse.unquote(url)
        
        # Extract video data
        try:
            data = extractor.extract_video_data(url)
        except Exception as e:
            return jsonify({
                'error': str(e),
                'status': 'failed'
            }), 400
        
        video_info = data['video_info']
        all_formats = data['formats']
        
        # Count available formats
        video_formats = len([f for f in all_formats if f['has_video']])
        audio_formats = len([f for f in all_formats if f['has_audio'] and not f['has_video']])
        
        response = {
            'status': 'success',
            'extraction_method': 'custom_html_parser',
            'video_info': {
                'id': video_info['id'],
                'title': video_info['title'],
                'author': video_info['author'],
                'channel_id': video_info['channel_id'],
                'duration': video_info['duration'],
                'view_count': video_info['view_count'],
                'description': video_info['description'],
                'thumbnail': video_info['thumbnail'],
                'upload_date': video_info['upload_date'],
                'category': video_info['category'],
                'keywords': video_info['keywords'][:10] if video_info['keywords'] else [],
                'is_live': video_info['is_live']
            },
            'format_summary': {
                'total_formats': len(all_formats),
                'video_formats': video_formats,
                'audio_only_formats': audio_formats
            }
        }
        
        return jsonify(response)
    
    except Exception as e:
        logger.error(f"Error in video_info: {str(e)}")
        return jsonify({
            'error': f'Failed to get video info: {str(e)}',
            'status': 'failed'
        }), 500

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'service': 'Custom YouTube Downloader API',
        'method': 'Direct HTML parsing (no yt-dlp)',
        'timestamp': datetime.now().isoformat()
    })

@app.errorhandler(404)
def not_found(error):
    return jsonify({
        'error': 'Endpoint not found',
        'status': 'failed',
        'available_endpoints': [
            '/api/youtube-downloader',
            '/api/video-info',
            '/health'
        ]
    }), 404

@app.errorhandler(500)
def internal_error(error):
    return jsonify({
        'error': 'Internal server error',
        'status': 'failed'
    }), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
