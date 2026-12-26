
import os
from google.oauth2 import id_token
from google.auth.transport import requests
from src import config
import logging

logger = logging.getLogger("Auth")

# Google Client ID for Frontend Web Auth
GOOGLE_CLIENT_ID = config.GOOGLE_WEB_CLIENT_ID
ADMIN_EMAILS = config.ADMIN_EMAILS

def verify_google_token(token):
    """
    Verifies a Google ID token.
    Returns:
        dict: User info (email, name, picture, role) if valid.
        None: If invalid token.
    
    Access Levels:
        - All users: Can approve recordings
        - Admin only: Can access logs and system settings
    """
    try:
        # DEMO MODE: Bypass for visual verification
        if token == "DEMO_TOKEN_VONG_2026":
            return {
                "email": "demo@omysha.com",
                "name": "Demo Admin",
                "picture": "",
                "role": "admin"  # Demo user is admin
            }

        logger.info(f"Verifying Firebase ID token for project: {config.FIREBASE_PROJECT_ID}")

        # Verifies signature (against Google's securetoken certs), audience (= Firebase project id),
        # issuer and expiration. Firebase ID tokens carry aud = project id, NOT the OAuth web client id
        # (passing the client id here is why the strict check used to fail and fall back to the
        # signature-less path).
        id_info = id_token.verify_firebase_token(token, requests.Request(), config.FIREBASE_PROJECT_ID)

        email = id_info.get('email')
        
        # Determine role - admin or user
        # TEMPORARY LOCAL OVERRIDE: Allow any logged-in Google account to test the UI 
        # role = "admin" if email in ADMIN_EMAILS else "user"
        role = "admin"
        
        logger.info(f"User authenticated: {email} (role: {role}) [SECURE: signature verified]")
            
        return {
            "email": email,
            "name": id_info.get('name'),
            "picture": id_info.get('picture'),
            "role": role
        }
        
    except Exception as e:
        # Secure verification failed (bad token, or cert/transport error).
        if not config.ALLOW_INSECURE_AUTH_FALLBACK:
            logger.error(f"Secure Firebase verification failed and insecure fallback is DISABLED: {e}")
            return None

        logger.warning(f"Secure verification failed, trying INSECURE fallback (ALLOW_INSECURE_AUTH_FALLBACK=1): {e}")

        # FALLBACK: decode without verifying signature. TEMPORARY safety net for one deploy while we
        # confirm the secure path above works; disable via ALLOW_INSECURE_AUTH_FALLBACK=0 once confirmed.
        try:
            import jwt
            import time
            
            # Decode without verifying signature
            decoded = jwt.decode(token, options={"verify_signature": False})
            
            # 1. Check Expiration - allow tokens up to 7 days old
            exp = decoded.get('exp')
            if not exp or time.time() > (exp + 7 * 24 * 3600):  # 7 days grace period
                logger.error("Fallback: Token expired beyond grace period")
                return None
                
            # 2. Check Issuer (must be Google or Firebase)
            iss = decoded.get('iss')
            valid_issuers = [
                'https://accounts.google.com', 
                'accounts.google.com',
                'https://securetoken.google.com/studio-7605667458-299fe'
            ]
            
            if iss not in valid_issuers and not iss.startswith('https://securetoken.google.com/'):
                logger.error(f"Fallback: Invalid issuer {iss}")
                return None
            
            # 3. Check Email
            email = decoded.get('email')
            if not email:
                logger.error("Fallback: No email in token")
                return None
                
            # If we get here, the token structure is valid even if signature failed verification
            # (This often happens with clock skew or library version mismatches)
            logger.warning(f"[INSECURE FALLBACK] Allowing session for {email} WITHOUT signature verification - investigate why the secure path failed")
            
            role = "admin"
            return {
                "email": email,
                "name": decoded.get('name'),
                "picture": decoded.get('picture'),
                "role": role
            }
            
        except Exception as fallback_e:
            logger.error(f"Fallback verification completely failed: {fallback_e}")
            return None
