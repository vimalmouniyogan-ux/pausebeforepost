import os
import re
import time
import streamlit as st
from PIL import Image
from pydantic import BaseModel, Field
from google import genai
from google.genai import types

st.set_page_config(page_title="PauseBeforePost", page_icon="🛡️", layout="wide")

st.markdown("""
<style>
    /* 1. Futuristic Deep Space Background */
    .stApp {
        background: radial-gradient(circle at 15% 15%, #161b33 0%, #090d16 50%, #04060b 100%) !important;
        color: #f1f5f9 !important;
    }

    /* 2. Force ALL Labels, Paragraphs & Sidebar Text to Bright White/Silver */
    label, p, span, div, .stMarkdown, [data-testid="stWidgetLabel"] p {
        color: #e2e8f0 !important;
    }
    [data-testid="stWidgetLabel"] p {
        font-weight: 600 !important;
        font-size: 0.95rem !important;
        color: #93c5fd !important; /* Soft glowing cyan-blue labels */
    }

    /* 3. Neon Gradient Title */
    h1 {
        background: linear-gradient(90deg, #00f2fe 0%, #4facfe 50%, #c084fc 100%) !important;
        -webkit-background-clip: text !important;
        -webkit-text-fill-color: transparent !important;
        font-weight: 800 !important;
    }
    h2, h3 {
        color: #f8fafc !important;
    }

    /* 4. Fix the White Alert Banner -> Sleek Neon Cyan Glass */
    [data-testid="stAlert"] {
        background: rgba(6, 182, 212, 0.12) !important;
        border: 1px solid rgba(34, 211, 238, 0.45) !important;
        border-radius: 12px !important;
        backdrop-filter: blur(10px);
    }
    [data-testid="stAlert"] p {
        color: #cffafe !important;
        font-weight: 500 !important;
    }

    /* 5. Glassmorphism Main Card Container */
    [data-testid="stVerticalBlockBorderWrapper"] {
        background: rgba(15, 23, 42, 0.65) !important;
        border: 1px solid rgba(56, 189, 248, 0.25) !important;
        border-radius: 16px !important;
        padding: 1rem !important;
        box-shadow: 0 10px 30px rgba(0, 0, 0, 0.6) !important;
    }

    /* 6. Dark Cyber Textarea & Dropdown Selectboxes */
    .stTextArea textarea {
        background-color: #0b1120 !important;
        color: #ffffff !important;
        border: 1px solid rgba(56, 189, 248, 0.4) !important;
        border-radius: 12px !important;
    }
    .stTextArea textarea:focus {
        border-color: #00f2fe !important;
        box-shadow: 0 0 15px rgba(0, 242, 254, 0.35) !important;
    }
    [data-baseweb="select"] > div {
        background-color: #0b1120 !important;
        color: #ffffff !important;
        border: 1px solid rgba(56, 189, 248, 0.4) !important;
        border-radius: 10px !important;
    }

    /* 7. Sleek Sidebar & Metrics */
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0b101d 0%, #060911 100%) !important;
        border-right: 1px solid rgba(56, 189, 248, 0.2) !important;
    }
    [data-testid="stMetricValue"] {
        color: #38bdf8 !important;
        font-weight: 800 !important;
    }

    /* 8. Glowing Action Button (Dark Text on Bright Gradient so it pops) */
    .stButton > button {
        background: linear-gradient(90deg, #00f2fe 0%, #4facfe 50%, #a855f7 100%) !important;
        border: none !important;
        border-radius: 12px !important;
        padding: 0.65rem 1.5rem !important;
        box-shadow: 0 0 20px rgba(56, 189, 248, 0.45) !important;
    }
    .stButton > button p {
        color: #04060b !important;
        font-weight: 800 !important;
        font-size: 1rem !important;
    }
    .stButton > button:hover {
        box-shadow: 0 0 30px rgba(0, 242, 254, 0.8) !important;
        transform: translateY(-1px);
    }

    #MainMenu, footer, header {visibility: hidden;}
</style>
""", unsafe_allow_html=True)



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


def call_gemini_with_retry(client, contents, schema):
    models_to_try = ["gemini-3.5-flash-lite", "gemini-3.5-flash-lite"]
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
    res = call_gemini_with_retry(client,list((image, prompt)), ImageAnalysis)

    return ImageAnalysis.model_validate_json(res.text)


if "streak" not in st.session_state:
    st.session_state.streak = 0

with st.sidebar:
    try:
        st.image("logo.png", width=70)
    except Exception:
        pass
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
    uploaded_img = st.file_uploader("Upload a screenshot, meme, or photo to check before posting:", type=["png", "jpg", "jpeg", "webp"])
    img_plat = st.selectbox("Target Platform:", ["Instagram Story / Post", "Class WhatsApp Group", "Discord / Gaming", "Snapchat"], key="img_plat")

    if uploaded_img is not None:
        image = Image.open(uploaded_img)
        st.image(image, caption="Uploaded Preview", width=300)
        if st.button("🖼️ Analyze Image Before Posting", type="primary", use_container_width=True):
            api_key = get_api_key()
            if not api_key:
                st.error("API key not configured in Streamlit Secrets.")
            else:
                with st.spinner("Scanning image text and visual context..."):
                    try:
                        client = get_gemini_client(api_key)
                        img_out = analyze_image_post(client, image, img_plat)
                        st.session_state.streak += 1
                        streak_box.metric("🌟 Kindness Streak", f"{st.session_state.streak} Checks")
                        st.divider()
                        im1, im2 = st.columns(2)
                        im1.metric("Empathy Score", f"{img_out.empathy_score} / 100")
                        im1.progress(img_out.empathy_score / 100)
                        im2.metric("Risk Level", img_out.risk_level)
                        st.write("**🔍 Detected Text & Context:**", img_out.detected_text_and_context)
                        st.warning(f"**👀 Perspective Flip:** {img_out.perspective_flip}")
                        st.success(f"**💡 Constructive Advice:** {img_out.constructive_advice}")
                    except Exception as e:
                        st.error(f"AI Error Details: {e}")


