"""
VisionArchive AI — Google Photos Library Integration Service

Provides utility functions to authenticate and fetch photos from the user's
Google Photos account using Google Photos Library API (v1).
"""
import logging
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def get_google_credentials(token_data: dict) -> Credentials:
    """
    Reconstructs Google OAuth2 Credentials object from JSON data stored in DB.
    """
    return Credentials(
        token=token_data.get("access_token"),
        refresh_token=token_data.get("refresh_token"),
        token_uri=token_data.get("token_uri", "https://oauth2.googleapis.com/token"),
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        scopes=token_data.get("scopes", []),
    )


def get_photos_list(credentials: Credentials, page_size: int = 100) -> list:
    """
    Fetches the list of photos (mediaItems) from the user's Google Photos library.
    
    API Notes:
      - Requires the 'https://www.googleapis.com/auth/photoslibrary.readonly' scope.
      - Requires 'Google Photos Library API' to be enabled in Google Cloud Console.
    """
    try:
        # Build photos library service client
        service = build('photoslibrary', 'v1', credentials=credentials, static_discovery=False)
        
        # Fetch photos
        results = service.mediaItems().list(pageSize=page_size).execute()
        items = results.get('mediaItems', [])
        
        logger.info(f"Successfully fetched {len(items)} media items from Google Photos.")
        return items
    except Exception as e:
        logger.error(f"Failed to fetch photos from Google Photos Library API: {str(e)}", exc_info=True)
        raise e
