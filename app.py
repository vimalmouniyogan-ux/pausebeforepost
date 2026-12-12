import os
import re
import time
import streamlit as st
from PIL import Image
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

st.set_page_config(page_title="PauseBeforePost", page_icon="🛡️", layout="wide")


class MessageAnalysis(BaseModel):
    empathy_score: int = Field(description="Score from 0 (harmful) to 100 (kind)")
    risk_level: str = Field(description="One of: Safe, Mildly Harsh, Cyberbullying / Harmful, Misinformation Risk")
    harm_explanation: str = Field(description="Simple explanation of why this works or could hurt someone.")
    perspective_flip: str = Field(description="2-sentence inner thought from the recipient's point of view.")
    rewrite_calm: str = Field(description="Calm and direct respectful alternative.")
    rewrite_constructive: str = Field(description="Constructive and empathetic alternative.")
    rewrite_boundary: str = Field(description="Polite boundary-setting alternative.")

class ImageAnalysis(BaseModel):
    empathy_score: int = Field(description="Score from 0 (harmful) to 100 (harmless)")
    risk_level: str = Field(description="One of: Safe, Mildly Teasing, Cyberbullying / Visual Mockery, Misinformation")
    detected_text_and_context: str = Field(description="Summary of text and visual cues in the image.")
    perspective_flip: str = Field(description="2-sentence inner thought from the targeted person's perspective.")
    constructive_advice: str = Field(description="Actionable advice or a kind caption/reply to use instead.")

CRISIS_KEYWORDS = [
    "kill myself", "want to die", "end my life", "self harm", "self-harm",
    "hurt myself", "nobody cares if i die", "suicidal", "cut myself",
    "hopeless", "can't go on", "want to disappear"
]

def get_api_key() -> str:
    try:
        if "GEMINI_API_KEY" in st.secrets:
            return st.secrets["GEMINI_API_KEY"]
    except Exception:
        pass
    return os.environ.get("GEMINI_API_KEY", "")

def check_crisis_distress(text: str) -> bool:
    return any(kw in text.lower() for kw in CRISIS_KEYWORDS)

def redact_pii(text: str):
    redacted = []
    email_pat = r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    if re.search(email_pat, text):
        text = re.sub(email_pat, '[EMAIL_REDACTED]', text)
        redacted.append("Email")
    phone_pat = r'(\+?\d{1,3}[\s-]?)?\b\d{10}\b'
    if re.search(phone_pat, text):
        text = re.sub(phone_pat, '[PHONE_REDACTED]', text)
        redacted.append("Phone Number")
    handle_pat = r'@[A-Za-z0-9_.]+'
    if re.search(handle_pat, text):
        text = re.sub(handle_pat, '[USER_HANDLE]', text)
        redacted.append("Username")
    return text, redacted

def show_crisis_helpline():
    st.error("🚨 PauseBeforePost Crisis Support Shield Activated")
    st.write("You are not alone. Please reach out to someone who can help right now:")
    st.write("- **Childline India (24/7 Free for Students):** Call **1098**")
    st.write("- **Tele-MANAS (24/7 National Mental Health Support):** Call **14416**")
    st.write("- **Trusted Adult:** Talk to a parent, school counselor, or teacher today.")
@st.cache_resource
def get_gemini_client(api_key: str):
    return genai.Client(api_key=api_key)

@st.cache_resource
def get_gemini_client(api_key: str):
    return genai.Client(api_key=api_key)

def call_gemini_with_retry(client, contents, schema):
    models_to_try = ["gemini-2.5-flash", "gemini-2.0-flash"]
    last_error = None
    for current_model in models_to_try:
        try:
            return client.models.generate_content(
                model=current_model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.4,
                ),
            )
        except Exception as e:
            last_error = e
            time.sleep(0.5)
    raise last_error

        try:
            res = client.models.generate_content(
                model=current_model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                    temperature=0.4,
                ),
            )
            status_box.empty()
            return res
        except Exception as e:
            if attempt < retries - 1:
                status_box.info("⚡ Switching to fast backup AI route...")
                time.sleep(1)
            else:
                status_box.empty()
                raise e


def analyze_text_message(client, clean_text: str, platform: str, tone_goal: str) -> MessageAnalysis:
    prompt = (
        "You are PauseBeforePost, an empathetic digital safety coach for middle-school students (Grades 6-8). "
        f"Platform: {platform}. Rewrite Goal: {tone_goal}. Draft Message: '{clean_text}'. "
        "Be context-aware (friendly gaming banter like 'gg' is Safe; personal insults or exclusion are Harmful). "
        "Keep explanations friendly, age-appropriate, and make perspective_flip realistic for a 13-year-old."
    )
    res = call_gemini_with_retry(client, prompt, MessageAnalysis)
    return MessageAnalysis.model_validate_json(res.text)

def analyze_image_post(client, image: Image.Image, platform: str) -> ImageAnalysis:
    prompt = (
        "You are PauseBeforePost, a multimodal digital safety coach for Grades 6-8 students. "
        f"Analyze this screenshot, meme, or photo before it is posted on {platform}. "
        "Check text inside the image, visual mockery, or exclusion. Do not repeat private phone numbers or emails."
    )
    res = call_gemini_with_retry(client, list((image, prompt)), ImageAnalysis)
    return ImageAnalysis.model_validate_json(res.text)

if "streak" not in st.session_state:
    st.session_state.streak = 1

with st.sidebar:
    st.title("🛡️ PauseBeforePost")
    st.caption("SparkX 2026 • Junior Track J2: KindSpace")
    st.divider()
    enable_pii = st.toggle("Auto-Redact Personal Info (PII)", value=True)
    st.caption("Masks phone numbers, emails, and @usernames locally before AI sees them.")
    st.divider()
    streak_box = st.empty()
streak_box.metric("🌟 Kindness Streak", f"{st.session_state.streak} Checks")


st.title("⏸️ PauseBeforePost")
st.subheader("Think, Flip Perspectives, and Post with Empathy")
st.success("🛡️ Active Safety Shield: Local Privacy Redaction & Student Crisis Support (Childline 1098) are ON.")

tab1, tab2 = st.tabs(["💬 Text & Chat Scanner", "🖼️ Screenshot & Meme Analyzer"])

with tab1:
    c1, c2 = st.columns([2, 1])
    with c1:
        draft = st.text_area("Paste the message you are about to send:", height=130)
    with c2:
        plat = st.selectbox("Where are you posting?", ["Class WhatsApp Group", "Gaming Chat", "Instagram Comment", "Direct Message"])
        goal = st.selectbox("Rewrite Goal:", ["Honest but Kind", "De-escalate Argument", "Polite Boundary"])

    if st.button("🔍 Pause & Analyze Message", type="primary", use_container_width=True):
        api_key = get_api_key()
        if not api_key:
            st.error("API key not configured in Streamlit Secrets.")
        elif not draft.strip():
            st.warning("Please type a message first.")
        elif check_crisis_distress(draft):
            show_crisis_helpline()
        else:
            clean_txt, masked = redact_pii(draft) if enable_pii else (draft, [])
            if masked:
                st.info(f"🔒 Privacy Shield masked {', '.join(masked)}: {clean_txt}")
            with st.spinner("Analyzing tone and recipient perspective..."):
                try:
                    client = get_gemini_client(api_key)
                    out = analyze_text_message(client, clean_txt, plat, goal)
                    st.session_state.streak += 1
                    streak_box.metric("🌟 Kindness Streak", f"{st.session_state.streak} Checks")


                    st.divider()
                    m1, m2 = st.columns(2)
                    m1.metric("Empathy Score", f"{out.empathy_score} / 100")
                    m1.progress(out.empathy_score / 100)
                    m2.metric("Risk Level", out.risk_level)
                    st.write("**🧠 AI Context Analysis:**", out.harm_explanation)
                    st.warning(f"**👀 Perspective Flip (How the Receiver Feels):** {out.perspective_flip}")
                    st.subheader("✨ KindSpace Smart Rewrites")
                    r1, r2, r3 = st.columns(3)
                    r1.success(f"**1. Calm & Direct**\n\n{out.rewrite_calm}")
                    r2.info(f"**2. Constructive**\n\n{out.rewrite_constructive}")
                    r3.warning(f"**3. Polite Boundary**\n\n{out.rewrite_boundary}")
                                except Exception as e:
                    st.error(f"AI Error Details: {e}")


with tab2:
    img_file = st.file_uploader("Upload Screenshot or Meme (PNG/JPG)", type=["png", "jpg", "jpeg"])
    img_plat = st.selectbox("Where will this be shared?", ["Class Group Chat", "Instagram Story", "Gaming Server"])
    if img_file is not None:
        img = Image.open(img_file)
        p1, p2 = st.columns(2)
        p1.image(img, caption="Preview", use_container_width=True)
        if p1.button("🖼️ Scan Image", type="primary", use_container_width=True):
            api_key = get_api_key()
            if not api_key:
                st.error("API key not configured in Streamlit Secrets.")
            else:
                with st.spinner("Scanning image..."):
                    try:
                        client = genai.Client(api_key=api_key)
                        i_out = analyze_image_post(client, img, img_plat)
                        st.session_state.streak += 1
                        p2.metric("Visual Empathy Score", f"{i_out.empathy_score} / 100")
                        p2.progress(i_out.empathy_score / 100)
                        p2.write(f"**Status:** {i_out.risk_level}")
                        p2.write(f"**🔎 Detected:** {i_out.detected_text_and_context}")
                        p2.warning(f"**👀 Perspective Flip:** {i_out.perspective_flip}")
                        p2.success(f"**💡 Suggestion:** {i_out.constructive_advice}")
                    except Exception:
                            st.warning("⚠️ The AI server is currently experiencing heavy traffic. Please click Scan Image again in a few seconds.")

