from turtle import width
import streamlit as st 
import random
import os
import json
from pathlib import Path
from video_play import play_video, display_photo,  _drive_embed_link, _drive_direct_link, _detect_media_type

def get_difficulty(difficulty_level):
    """Get difficulty level for a word (robust to unexpected DIFFICULTY_LEVELS types)."""
    if difficulty_level == 1:
        return "⭐"
    # If DIFFICULTY_LEVELS is a dict-like object
    if difficulty_level == 2:
        return "⭐⭐"
    if difficulty_level == 3:
        return "⭐⭐⭐"
    else:
        return "⭐⭐"


def create_word_widget(entry: dict, editable_expressions=True, editable_phrase=True, current_level=None):
    """Render the word card (meaning, expressions, phrase) and show video if provided.
    Handles local files, direct URLs, and attempts to convert Google Drive links.
    Also supplies an 'Open in external player' button that calls play_video()."""
    st.markdown("---")
    
    difficulty_level = entry.get('difficulty', 2)
    difficulty = get_difficulty(difficulty_level)
    # print(f"Difficulty for '{entry['word']}': {difficulty}")
    st.markdown(f"### 📚 {entry['word']} {difficulty}")
    
      
      
    # Add small spacing between expressions and phrase
    st.markdown("<div style='margin: 4px 0;'></div>", unsafe_allow_html=True)
       
    # Media handling (image or video)    
    media_path = entry.get('media') or entry.get('video')
    if media_path:
        # Detect media type automatically
        media_type = _detect_media_type(media_path)
        
        st.markdown("**Media:**")
        proj_root = Path(__file__).parent
        is_url = str(media_path).startswith(("http://", "https://"))
        if is_url:
            st.markdown(f"🔗 URL: {media_path}")
            
        else:
            # Handle based on media type
            if media_type == 'image':
                # Image handling
                if not is_url:
                    # Local image
                    img_path = Path(media_path)
                    if not img_path.is_absolute():
                        img_path = (proj_root / img_path).resolve()
                    if img_path.exists():
                        st.image(str(img_path), width)
                    else:
                        st.warning(f"Image file not found: {img_path}")
                else:
                    # URL image
                    try:
                        st.image(media_path, width)
                    except Exception as e:
                        st.error(f"Cannot load image: {e}")
                        st.markdown(f"[🖼️ Open image link]({media_path})")
            
            elif media_type == 'video':
                # Video handling
                if not is_url:
                    # Local video file
                    vp = Path(media_path)
                    if not vp.is_absolute():
                        vp = (proj_root / vp).resolve()
                    if vp.exists():
                        try:
                            st.video(str(vp))
                        except Exception:
                            try:
                                with open(vp, "rb") as vf:
                                    st.video(vf.read())
                            except Exception as e:
                                st.error(f"Cannot play local video: {e}")
                        # Provide external open button
                        random_num = random.randint(1, 100)
                        if st.button("Open in external player", key=f"open_ext_{entry['word']}_{random_num}"):
                            play_video(str(vp))
                    else:
                        st.warning(f"Video file not found: {vp}")
                        st.write(str(vp))
                elif "drive.google.com" in str(media_path):
                    # URL video handling
                    if "drive.google.com" in str(media_path):
                        # Google Drive video
                        embed_link = _drive_embed_link(media_path)
                        direct = _drive_direct_link(media_path)
                        
                        if embed_link:
                            st.info("🎥 Google Drive Video")
                            try:
                                st.markdown(
                                    f'<iframe src="{embed_link}" width="100%" height="400" frameborder="0" allowfullscreen></iframe>',
                                    unsafe_allow_html=True
                                )
                            except Exception as e:
                                st.warning(f"⚠️ Cannot embed video: {str(e)[:50]}")
                            
                            st.markdown(f"[📺 Open in browser]({media_path})")
                            random_num = random.randint(1, 100)
                            if st.button("🎬 Open in external player", key=f"open_ext_{entry['word']}_{random_num}"):
                                if direct:
                                    play_video(direct)
                                else:
                                    play_video(media_path)
                            else:
                                # Not a single-file share (maybe folder) — provide link + external open
                                st.markdown(f"[Open Google Drive link]({media_path})")
                                random_num = random.randint(1, 100)
                                if st.button("Open in external player", key=f"open_ext_{entry['word']}_{random_num}"):
                                    play_video(media_path)
                        else:
                            # Generic URL video: try to let Streamlit play it
                            random_num = random.randint(1, 100)
                            try:
                                st.video(media_path)
                            except Exception as e:
                                st.warning(f"⚠️ Cannot embed video from URL")
                                st.markdown(f"[📺 Open video link]({media_path})")
                                if st.button("🎬 Open in external player", key=f"open_ext_{entry['word']}_{random_num}"):
                                    play_video(media_path)
                else:
                    # Generic URL video
                    random_num = random.randint(1, 100)
                    try:
                        st.video(media_path)
                    except Exception as e:
                        st.warning(f"⚠️ Cannot embed video from URL")
                        st.markdown(f"[📺 Open video link]({media_path})")
                        if st.button("🎬 Open in external player", key=f"open_ext_{entry['word']}_{random_num}"):
                            play_video(media_path)
                        
            elif media_type == 'audio':
                # Audio handling
                if not is_url:
                    # Local audio file
                    audio_path = Path(media_path)
                    if not audio_path.is_absolute():
                        audio_path = (proj_root / audio_path).resolve()
                    if audio_path.exists():
                        st.audio(str(audio_path))
                    else:
                        st.warning(f"Audio file not found: {audio_path}")
                else:
                    # URL audio
                    try:
                        st.audio(media_path)
                    except Exception as e:
                        st.error(f"Cannot load audio: {e}")
                        st.markdown(f"[� Open audio link]({media_path})")
            
            else:
                # Unknown media type - try to determine by content
                st.info(f"📎 Media file detected (type: {media_type})")
                if not is_url:
                    # Local file with unknown type
                    unknown_path = Path(media_path)
                    if not unknown_path.is_absolute():
                        unknown_path = (proj_root / unknown_path).resolve()
                    if unknown_path.exists():
                        st.markdown(f"**File:** `{unknown_path.name}`")
                        # Try as image first, then video
                        col1, col2 = st.columns(2)
                        with col1:
                            if st.button("📷 Try as Image", key=f"img_{entry['word']}"):
                                try:
                                    st.image(str(unknown_path), width)
                                except Exception as e:
                                    st.error(f"Cannot display as image: {e}")
                        with col2:
                            if st.button("🎬 Try as Video", key=f"vid_{entry['word']}"):
                                try:
                                    st.video(str(unknown_path), width)
                                except Exception as e:
                                    st.error(f"Cannot play as video: {e}")
                    else:
                        st.warning(f"File not found: {unknown_path}")
                else:
                    # URL with unknown type
                    st.markdown(f"[🔗 Open media link]({media_path})")
                    col1, col2 = st.columns(2)
                    with col1:
                        if st.button("📷 Try as Image", key=f"img_{entry['word']}"):
                            try:
                                st.image(media_path, use_container_width=True)
                            except Exception as e:
                                st.error(f"Cannot display as image: {e}")
                    with col2:
                        if st.button("🎬 Try as Video", key=f"vid_{entry['word']}"):
                            try:
                                st.video(media_path)
                            except Exception as e:
                                st.error(f"Cannot play as video: {e}")
            
            st.markdown("---")
            
    # Larger font for Meaning with balanced styling
    st.markdown(f"<div class='balanced-meaning'><strong>Meaning:</strong> {entry.get('meaning','')}</div>", unsafe_allow_html=True)
    
