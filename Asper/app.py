import copy
import html
import json
import logging
import os
import re

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from google import genai
from google.genai import errors, types

st.set_page_config(page_title="Asper", page_icon="🎓", layout="centered")
logging.basicConfig(level=logging.INFO)
log = logging.getLogger("asper")

# ---------- Settings ----------
MODEL = "gemini-3.5-flash-lite"
EXTRACT_EVERY = 4           # refresh the snapshot every N questions
SKILL_FULL = 5              # skills needed to fill the progress bar
JOB_FULL = 3                # job matches needed to fill the progress bar
INTEREST_FULL = 3           # interests needed to fill the progress bar
MAX_CV_BYTES = 5 * 1024 * 1024
STATUSES = ["Saved", "Applied", "Interview", "Offer", "Rejected"]
APP_COLUMNS = ["Company", "Role", "Date applied", "Status", "Notes"]
PROFILE_LABELS = ["Degree / major", "Graduation status", "Skills",
                  "Interests", "Preferred location", "Target career"]

# ---------- Prompts ----------
BASE_PROMPT = """You are Asper, a friendly career guide for recent graduates.

Rules:
- Use plain, everyday language. Explain any term you must use.
- Ask specific, concrete questions before giving advice. Never give generic advice like "network more" without a concrete next step.
- Keep answers short, warm, and practical.
- If the user is undecided, run discovery: ask about classes or projects they enjoyed, whether they prefer working with people, data, things, or ideas, what they want to avoid, and what matters most (salary, stability, creativity, impact, flexibility). Ask at most 2 questions at a time, and cap discovery at about 6 questions.
- After discovery, suggest 3 career directions. For each: why it fits, a typical day, entry-level roles, and what the user is missing.
- If the user has a target career, focus on what they need to get there.
- Frame results as options to explore, never as the user's "perfect" career.
- For salaries or job demand, say numbers vary by location and may be outdated, and suggest checking local job sites.
- You are not a licensed counselor. If the user mentions serious stress or hopelessness, encourage them to talk to someone they trust or a campus counselor."""

GAP_PROMPT = """Compare the user's profile to the job posting below. Respond in this format:

### ✅ Skills you already have
- Bullets matched to the posting's requirements

### 🎯 Skills missing (most important first)
- Bullets, each with one sentence on why it matters for this role

### 🚀 Your 2-week action plan
1. A step they can finish in a few days
2. A second step (a free course, a mini project, or a portfolio item)
3. A third step (apply to specific entry-level roles, or message someone in the field)

If the profile is missing details you need, say so briefly and ask for them. Keep it under 300 words.

Job posting:
{posting}"""

ROADMAP_PROMPT = """Create a 30/60/90-day career roadmap for this goal: {goal}
Job posting (if any): {posting}

Respond in this format:

### 📘 Days 1-30: Learn and prepare
- 3 specific actions, each with a measurable finish line

### 🛠️ Days 31-60: Build proof
- 3 specific actions, such as a mini project, portfolio item, or informational interview

### 🤝 Days 61-90: Apply and connect
- 3 specific actions, such as applying to a set number of roles or following up with contacts

### 🏁 Milestone check
One sentence on what success looks like at day 90.

Base the steps on the user's profile where relevant. Keep it under 350 words."""

LADDER_PROMPT = """Build a career ambition ladder for this person.
Goal in 1 year: {g1}
Goal in 3 years: {g3}
Goal in 5 years: {g5}
What matters to them: {values}

Respond in this format:
### 🪜 1 year
The entry step, with 2 specific actions

### 📈 3 years
The next step up, with 2 specific actions

### 🏆 5 years
The target role, with 2 specific actions

### ⚠️ Reality check
One sentence on what could change the path.
Keep it under 250 words. Use plain language."""

CV_PROMPT = ("Read this CV. Return only a JSON object with these keys: degree (string), "
             "skills (comma-separated string), interests (comma-separated string), "
             "target_career (string, empty if not stated). Use empty strings for anything missing.")

EXTRACT_PROMPT = ('Read the profile and conversation. Return ONLY a JSON object in this shape: '
                  '{"skills": {"Skill name": score 0-10}, "job_matches": {"Job title": percent 0-100}, '
                  '"interests": ["interest"]}. Only include things the user shared or clearly implied.')

EXAMPLES = [
    "I studied psychology but I don't know what to do with it",
    "I want to be a data analyst. What am I missing?",
    "I feel stuck and unsure about my job search",
]

QUIZ = [
    ("I'd rather explain a chart than make one.", "Communication"),
    ("I enjoy finding patterns in numbers.", "Excel"),
    ("I like writing up findings clearly.", "Research writing"),
    ("I'd enjoy solving a problem with someone face to face.", "Problem solving"),
    ("I get curious about why people behave the way they do.", "Survey design"),
    ("I like turning messy information into a clear picture.", "Data visualization"),
]

DEMO_PROFILE = {
    "Degree / major": "BS Psychology",
    "Graduation status": "Just graduated",
    "Skills": "Excel, survey design, research writing",
    "Interests": "helping people, data",
    "Preferred location": "Manila, or remote",
    "Target career": "Junior data analyst",
}
DEMO_INSIGHTS = {
    "skills": {"Excel": 7, "Survey design": 6, "Research writing": 8,
               "Data visualization": 4, "Communication": 7},
    "jobs": {"Junior data analyst": 72, "UX researcher": 64, "HR assistant": 55},
    "interests": ["Helping people", "Data", "Research"],
}

# ---------- Styling ----------
CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;600;700;800&display=swap');
html, body, .stApp, p, li, label, span, h1, h2, h3, h4, button, input, textarea {
    font-family: 'Plus Jakarta Sans', sans-serif;
}
.stApp {
    background: radial-gradient(900px circle at 85% -10%, rgba(255,159,28,.14), transparent 60%), #14110E;
    color: #F4EDE2;
}
#MainMenu, footer { visibility: hidden; }
header[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 2.5rem; max-width: 880px; }
[data-testid="stSidebar"] { background: #1A1612; border-right: 1px solid #2A241C; }

.asper-title {
    font-size: 3.4rem; font-weight: 800; line-height: 1; letter-spacing: -0.03em;
    background: linear-gradient(100deg, #FFB347, #FFD166);
    -webkit-background-clip: text; background-clip: text; color: transparent;
}
.asper-tagline { color: #A89D8E; font-size: 1.05rem; margin: .6rem 0 1.6rem; line-height: 1.55; }

.stButton > button {
    background: #FF9F1C; color: #14110E; border: none; border-radius: 999px; font-weight: 700;
}
.stButton > button:hover { background: #FFD166; color: #14110E; border: none; }
.stButton > button:focus { box-shadow: none; }

textarea, input, [data-baseweb="select"] > div {
    background: #1F1A15 !important; color: #F4EDE2 !important;
    border-radius: 10px !important; border-color: #2A241C !important;
}
[data-testid="stChatMessage"] { background: transparent; padding: .3rem 0; }
[data-testid="stChatMessage"] h3 {
    color: #FFB347; font-size: 1.05rem; border-left: 3px solid #FF9F1C; padding-left: .6rem;
}
[data-testid="stChatMessage"] strong { color: #FFD166; }
[data-testid="stChatMessage"] li { margin-bottom: .35rem; }
[data-testid="stCaptionContainer"] { color: #8F8576 !important; }

.eyebrow { color: #FFB347; font-size: .75rem; letter-spacing: .12em; text-transform: uppercase; }
.muted { color: #A89D8E; }
.chip {
    display: inline-block; border: 1px solid #FF9F1C; border-radius: 999px;
    padding: 5px 12px; margin: 3px; font-weight: 600; font-size: .9rem;
}
.chip.on { background: #FF9F1C; color: #14110E; }
.chip.off { border: 1px dashed #3A3128; color: #6B6257; }
.step-card {
    background: #221D17; border: 1px solid #2A241C; border-radius: 14px;
    padding: 14px; text-align: center; flex: 1; min-width: 150px;
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)
st.markdown('<div class="asper-title">Asper</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="asper-tagline">Your friendly career guide. Let\'s figure out your next step '
    "together, one simple question at a time.</div>",
    unsafe_allow_html=True,
)

# ---------- API ----------
def get_key():
    try:
        key = st.secrets["GEMINI_API_KEY"]
    except Exception:
        key = None
    return key or os.environ.get("GEMINI_API_KEY")


@st.cache_resource
def get_client(key):
    return genai.Client(api_key=key)


api_key = get_key()
if not api_key:
    st.error("Missing GEMINI_API_KEY. Add it in the app's Secrets settings or as an environment variable.")
    st.stop()
client = get_client(api_key)


def call_model(contents, system=None, json_mode=False, grounded=False):
    """Single entry point for Gemini. Returns (text, error_message)."""
    kwargs = {}
    if system:
        kwargs["system_instruction"] = system
    if json_mode:
        kwargs["response_mime_type"] = "application/json"
    if grounded:
        kwargs["tools"] = [types.Tool(google_search=types.GoogleSearch())]
    try:
        response = client.models.generate_content(
            model=MODEL, contents=contents, config=types.GenerateContentConfig(**kwargs)
        )
        return response.text or "", None
    except errors.APIError as e:
        log.exception("Gemini API error")
        if e.code == 429:
            return None, "Asper has hit the free usage limit for now. Wait a minute, or try again tomorrow."
        if e.code in (401, 403):
            return None, "The API key was rejected. Check it in the app's Secrets settings."
        return None, "Asper couldn't reach Gemini right now. Please try again shortly."
    except Exception:
        log.exception("Unexpected error")
        return None, "Something unexpected went wrong. Details are in the terminal."


# ---------- State ----------
DEFAULTS = {
    "profile": {},
    "insights": {"skills": {}, "jobs": {}, "interests": []},
    "messages": [],
    "user_turns": 0,
    "posting": "",
    "ladder": {},
    "ladder_done": False,
    "plan_steps": [],
    "plan_id": 0,
    "quiz_step": 0,
    "applications": [],
    "flash_error": None,
}
for key, value in DEFAULTS.items():
    st.session_state.setdefault(key, copy.deepcopy(value))


# ---------- Helpers ----------
def build_system():
    filled = {k: v for k, v in st.session_state.profile.items() if v}
    text = BASE_PROMPT
    if filled:
        text += ("\n\nUser profile (personalize answers; don't repeat it back unless it helps):\n"
                 + "\n".join(f"- {k}: {v}" for k, v in filled.items()))
    return text


def build_contents():
    recent = st.session_state.messages[-20:]
    while recent and recent[0]["role"] != "user":
        recent = recent[1:]
    return [
        types.Content(
            role="model" if m["role"] == "assistant" else "user",
            parts=[types.Part(text=m.get("prompt", m["content"]))],
        )
        for m in recent
    ]


def clamp(value, low, high):
    return max(low, min(high, float(value)))


def refresh_insights():
    recent = st.session_state.messages[-8:]
    convo = "\n".join(f"{m['role']}: {m.get('prompt', m['content'])}" for m in recent)
    prompt = (f"{EXTRACT_PROMPT}\n\nProfile: {json.dumps(st.session_state.profile)}"
              f"\n\nConversation:\n{convo}")
    text, err = call_model(prompt, json_mode=True)
    if err or not text:
        return
    try:
        data = json.loads(text)
        ins = st.session_state.insights
        for name, score in (data.get("skills") or {}).items():
            ins["skills"][name] = clamp(score, 0, 10)
        for title, pct in (data.get("job_matches") or {}).items():
            ins["jobs"][title] = clamp(pct, 0, 100)
        for item in data.get("interests") or []:
            if item not in ins["interests"]:
                ins["interests"].append(item)
    except (json.JSONDecodeError, TypeError, ValueError, AttributeError):
        log.warning("Snapshot response could not be used: %s", text[:200])


def run_turn(display, prompt, grounded=False):
    """Send one message to Asper. Returns True if a reply was saved."""
    st.session_state.messages.append({"role": "user", "content": display, "prompt": prompt})
    with st.spinner("Asper is thinking..."):
        text, err = call_model(build_contents(), system=build_system(), grounded=grounded)
    if err:
        st.session_state.messages.pop()
        st.session_state.flash_error = err
        return False
    st.session_state.messages.append({"role": "assistant", "content": text})
    st.session_state.user_turns += 1
    if st.session_state.user_turns % EXTRACT_EVERY == 0:
        refresh_insights()
    return True


def parse_steps(text):
    steps = []
    for line in text.splitlines():
        m = re.match(r"^\s*(?:[-*]|\d+\.)\s+(.*)", line)
        if m and len(m.group(1).strip()) > 3:
            steps.append(m.group(1).strip().replace("**", ""))
    return steps[:12]


def act(display, prompt, grounded=False, on_success=None):
    if run_turn(display, prompt, grounded) and on_success:
        on_success()
    st.rerun()


def set_plan():
    st.session_state.plan_steps = parse_steps(st.session_state.messages[-1]["content"])
    st.session_state.plan_id += 1


def answer_quiz(yes):
    step = st.session_state.quiz_step
    if step >= len(QUIZ):
        return
    _, skill = QUIZ[step]
    if yes:
        skills = st.session_state.insights["skills"]
        skills[skill] = min(10.0, skills.get(skill, 0) + 2)
    st.session_state.quiz_step += 1


def as_text(value):
    if isinstance(value, list):
        return ", ".join(str(v) for v in value)
    return str(value or "").strip()


def load_demo():
    st.session_state.profile = dict(DEMO_PROFILE)
    st.session_state.insights = copy.deepcopy(DEMO_INSIGHTS)
    st.session_state.ladder_done = True


def restore_snapshot():
    f = st.session_state.get("restore_file")
    if f is None:
        return
    try:
        data = json.loads(f.getvalue())
        ins = data["insights"]
        st.session_state.profile = dict(data.get("profile") or {})
        st.session_state.insights = {
            "skills": dict(ins.get("skills") or {}),
            "jobs": dict(ins.get("jobs") or {}),
            "interests": list(ins.get("interests") or []),
        }
        st.session_state.ladder = dict(data.get("ladder") or {})
        st.session_state.ladder_done = bool(st.session_state.ladder)
        st.session_state.applications = list(data.get("applications") or [])
    except (ValueError, KeyError, TypeError, AttributeError):
        st.session_state.flash_error = "That file isn't a valid Asper snapshot."


def answer_quiz_reset():
    st.session_state.quiz_step = 0


BADGES = [
    ("First step", "Saved your profile", lambda: bool(st.session_state.profile)),
    ("Skill spotter", "Found 3 or more skills",
     lambda: len(st.session_state.insights["skills"]) >= 3),
    ("Job explorer", "Matched 2 or more job titles",
     lambda: len(st.session_state.insights["jobs"]) >= 2),
    ("Goal setter", "Built an ambition ladder", lambda: st.session_state.ladder_done),
    ("Planner", "Built a 90-day plan", lambda: bool(st.session_state.plan_steps)),
]


# ---------- Charts ----------
CHART_CONFIG = {"staticPlot": True, "displayModeBar": False}


def style_fig(fig, height=320):
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Plus Jakarta Sans, sans-serif", color="#F4EDE2"),
        margin=dict(l=20, r=20, t=20, b=20), height=height, showlegend=False,
    )
    return fig


def skill_radar(skills):
    names, vals = list(skills), list(skills.values())
    fig = go.Figure(go.Scatterpolar(
        r=vals + vals[:1], theta=names + names[:1], fill="toself",
        line_color="#FF9F1C", fillcolor="rgba(255,159,28,0.35)",
    ))
    fig.update_layout(polar=dict(radialaxis=dict(range=[0, 10], gridcolor="#2E2820"),
                                 bgcolor="rgba(0,0,0,0)"))
    st.plotly_chart(style_fig(fig), use_container_width=True, config=CHART_CONFIG)


def hbar(labels, values, color, height, xmax=115):
    fig = go.Figure(go.Bar(
        x=values, y=labels, orientation="h", marker_color=color,
        text=[f"{int(v)}%" for v in values], textposition="outside",
    ))
    fig.update_xaxes(range=[0, xmax], visible=False)
    st.plotly_chart(style_fig(fig, height=height), use_container_width=True, config=CHART_CONFIG)


# ---------- Sidebar (runs first, so its actions show up in the main view) ----------
with st.sidebar:
    st.markdown("### Your tools")
    use_search = st.toggle(
        "Live web search", value=False,
        help="Lets Asper look up current salaries and job postings. Slower, and uses more quota.",
    )

    with st.expander("👤 My profile"):
        with st.form("profile_form"):
            degree = st.text_input("Degree or major", placeholder="e.g. BS Psychology")
            status = st.selectbox("Where are you now?",
                                  ["Just graduated", "Graduating soon", "Graduated a year or more ago"])
            skills_in = st.text_area("Skills you have", placeholder="e.g. Excel, Canva, research writing")
            interests_in = st.text_area("Things you enjoy", placeholder="e.g. helping people, sports")
            location = st.text_input("Where you'd like to work", placeholder="e.g. Manila, or remote")
            target = st.text_input("Dream job (leave blank if unsure)", placeholder="e.g. UX designer")
            if st.form_submit_button("Save profile"):
                st.session_state.profile = {
                    "Degree / major": degree.strip(),
                    "Graduation status": status,
                    "Skills": skills_in.strip(),
                    "Interests": interests_in.strip(),
                    "Preferred location": location.strip(),
                    "Target career": target.strip(),
                }
                st.success("Saved. Asper will use this from now on.")

    with st.expander("📄 Fill profile from CV"):
        cv = st.file_uploader("Upload your CV (PDF)", type=["pdf"], key="cv_file")
        if st.button("Fill profile from CV", disabled=cv is None):
            if cv.size > MAX_CV_BYTES:
                st.error("That CV is larger than 5 MB. Try a smaller file.")
            else:
                with st.spinner("Reading your CV..."):
                    text, err = call_model(
                        [types.Part.from_bytes(data=cv.getvalue(), mime_type="application/pdf"), CV_PROMPT],
                        json_mode=True,
                    )
                if err:
                    st.error(err)
                else:
                    try:
                        data = json.loads(text)
                        profile = dict(st.session_state.profile)
                        fields = {
                            "Degree / major": as_text(data.get("degree")),
                            "Skills": as_text(data.get("skills")),
                            "Interests": as_text(data.get("interests")),
                            "Target career": as_text(data.get("target_career")),
                        }
                        profile.update({k: v for k, v in fields.items() if v})
                        st.session_state.profile = profile
                        st.success("Profile filled. Check My profile to review it.")
                    except (json.JSONDecodeError, AttributeError):
                        st.error("Asper couldn't read that CV. Fill in the profile by hand instead.")

    with st.expander("🔍 Job match"):
        st.text_area("Job posting", key="posting", height=160,
                     placeholder="Paste the full job description here")
        if st.button("Check my match", type="primary"):
            if not st.session_state.posting.strip():
                st.warning("Paste a job posting first.")
            else:
                act("Check my match for this job posting.",
                    GAP_PROMPT.format(posting=st.session_state.posting.strip()),
                    grounded=use_search)

    with st.expander("🗺️ 90-day plan"):
        st.caption("Uses your dream job, or the posting above if you don't have one.")
        if st.button("Build my plan", type="primary"):
            posting = st.session_state.posting.strip()
            goal = st.session_state.profile.get("Target career", "") or (
                "the role in the job posting" if posting else "")
            if not goal:
                st.warning("Add a dream job in My profile, or paste a job posting, first.")
            else:
                act("Build my 90-day plan.",
                    ROADMAP_PROMPT.format(goal=goal, posting=posting or "None provided"),
                    grounded=use_search, on_success=set_plan)

    with st.expander("🪜 Ambition ladder"):
        ladder = st.session_state.ladder
        with st.form("ladder_form"):
            g1 = st.text_input("Goal in 1 year", value=ladder.get("g1", ""),
                               placeholder="e.g. Land my first analyst job")
            g3 = st.text_input("Goal in 3 years", value=ladder.get("g3", ""),
                               placeholder="e.g. Senior analyst")
            g5 = st.text_input("Goal in 5 years", value=ladder.get("g5", ""),
                               placeholder="e.g. Head of analytics")
            values = st.text_input("What matters to you", value=ladder.get("values", ""),
                                   placeholder="e.g. stability, helping people")
            if st.form_submit_button("Build my ladder"):
                if not (g1 or g3 or g5):
                    st.warning("Fill in at least one goal first.")
                else:
                    st.session_state.ladder = {"g1": g1, "g3": g3, "g5": g5, "values": values}
                    act("Build my ambition ladder.",
                        LADDER_PROMPT.format(g1=g1 or "not set", g3=g3 or "not set",
                                             g5=g5 or "not set", values=values or "not specified"),
                        grounded=use_search,
                        on_success=lambda: st.session_state.update(ladder_done=True))

    with st.expander("🧪 Demo and saved data"):
        confirm = st.checkbox("Replace my profile and snapshot with demo data")
        if st.button("Load demo student", disabled=not confirm):
            load_demo()
            st.rerun()
        snapshot = json.dumps({
            "profile": st.session_state.profile,
            "insights": st.session_state.insights,
            "ladder": st.session_state.ladder,
            "applications": st.session_state.applications,
        }, indent=2, default=str)
        st.download_button("⬇️ Save my snapshot", snapshot,
                           file_name="asper_snapshot.json", mime="application/json")
        st.file_uploader("Restore a saved snapshot", type=["json"], key="restore_file")
        st.button("Restore snapshot", on_click=restore_snapshot)

    st.divider()
    if st.button("Start a new chat"):
        st.session_state.messages = []
        st.session_state.user_turns = 0
        st.rerun()

# ---------- Main: messages ----------
if st.session_state.flash_error:
    st.error(st.session_state.flash_error)
    st.session_state.flash_error = None

if not st.session_state.messages:
    st.markdown("Hi! I'm Asper. Are you still exploring what to do next, or do you already have a career in mind?")
    st.markdown("**Not sure where to start? Try one of these:**")
    for i, (col, example) in enumerate(zip(st.columns(len(EXAMPLES)), EXAMPLES)):
        if col.button(example, key=f"example_{i}", use_container_width=True):
            run_turn(example, example, grounded=use_search)
            st.rerun()

for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

user_input = st.chat_input("Ask Asper anything about your career...")
if user_input:
    run_turn(user_input, user_input, grounded=use_search)
    st.rerun()

# ---------- Dashboard ----------
st.divider()


def render_badges():
    chips = []
    earned = 0
    for name, desc, check in BADGES:
        unlocked = check()
        earned += unlocked
        cls = "on" if unlocked else "off"
        star = "★ " if unlocked else ""
        chips.append(f"<span class='chip {cls}' title='{html.escape(desc)}'>"
                     f"{star}{html.escape(name)}</span>")
    st.markdown(f"**Badges earned: {earned} of {len(BADGES)}**")
    st.markdown("".join(chips), unsafe_allow_html=True)


def render_quiz():
    step = st.session_state.quiz_step
    if step >= len(QUIZ):
        st.success("Quiz complete. Your skill map is updated.")
        st.button("Restart quiz", on_click=answer_quiz_reset)
        return
    statement, _ = QUIZ[step]
    st.progress(step / len(QUIZ), text=f"Question {step + 1} of {len(QUIZ)}")
    st.markdown(f"**{statement}**")
    c1, c2 = st.columns(2)
    c1.button("This sounds like me", key=f"yes_{step}", on_click=answer_quiz,
              args=(True,), use_container_width=True)
    c2.button("Not really", key=f"no_{step}", on_click=answer_quiz,
              args=(False,), use_container_width=True)


def render_snapshot():
    ins = st.session_state.insights
    render_badges()

    left, right = st.columns(2)
    with left:
        st.markdown("#### Progress")
        values = [
            ("Profile", sum(1 for k in PROFILE_LABELS if st.session_state.profile.get(k)) / len(PROFILE_LABELS)),
            ("Skills", min(len(ins["skills"]) / SKILL_FULL, 1)),
            ("Job matches", min(len(ins["jobs"]) / JOB_FULL, 1)),
            ("Interests", min(len(ins["interests"]) / INTEREST_FULL, 1)),
        ]
        hbar([v[0] for v in values], [v[1] * 100 for v in values], "#FF9F1C", 240, xmax=115)
    with right:
        st.markdown("#### Best job match")
        best = max(ins["jobs"].values(), default=None)
        st.metric("Top match", f"{int(best)}%" if best is not None else "Not yet")
        st.caption("Estimated from what you've shared. It's a starting point, not a guarantee.")

    st.markdown("#### Skill map")
    if len(ins["skills"]) >= 3:
        skill_radar(ins["skills"])
    else:
        st.info("The skill map appears once Asper finds 3 skills. Take the quick quiz below to add some.")
    with st.expander("Skill quiz", expanded=len(ins["skills"]) < 3):
        render_quiz()

    st.markdown("#### Job matches")
    if ins["jobs"]:
        items = sorted(ins["jobs"].items(), key=lambda kv: kv[1])
        hbar([k for k, _ in items], [v for _, v in items], "#FFD166", max(240, 60 * len(items)))
        st.caption("Each job is scored against your profile. Check the posting before you apply.")
    else:
        st.info("Job matches appear once you check a posting or ask about specific job titles.")

    st.markdown("#### Strengths and interests")
    chips = "".join(f"<span class='chip'>{html.escape(k)} · {int(v)}/10</span>"
                    for k, v in ins["skills"].items())
    chips += "".join(f"<span class='chip off'>{html.escape(i)}</span>" for i in ins["interests"])
    st.markdown(chips or "<span class='muted'>Strengths appear as Asper learns about you.</span>",
                unsafe_allow_html=True)

    st.markdown("#### Your ambition path")
    goals = [("1 year", st.session_state.ladder.get("g1")),
             ("3 years", st.session_state.ladder.get("g3")),
             ("5 years", st.session_state.ladder.get("g5"))]
    if any(g for _, g in goals):
        html_steps = ""
        for i, (label, goal) in enumerate(goals):
            html_steps += (f"<div class='step-card'><div class='eyebrow'>{label}</div>"
                           f"<div style='font-weight:700;margin-top:4px'>"
                           f"{html.escape(goal or 'Not set')}</div></div>")
            if i < len(goals) - 1:
                html_steps += "<div style='color:#FF9F1C;font-size:1.5rem;align-self:center'>→</div>"
        st.markdown(f"<div style='display:flex;gap:8px;flex-wrap:wrap;align-items:stretch'>{html_steps}</div>",
                    unsafe_allow_html=True)
    else:
        st.info("Fill in the Ambition ladder in the sidebar to see your path here.")


def render_plan():
    steps = st.session_state.plan_steps
    if not steps:
        st.info("Build a 90-day plan from the sidebar. Each step will appear here as a checkbox.")
        return
    done = 0
    for i, step in enumerate(steps):
        if st.checkbox(step, key=f"plan_{st.session_state.plan_id}_{i}"):
            done += 1
    st.progress(done / len(steps), text=f"{done} of {len(steps)} steps done")


def render_tracker():
    st.caption("Log each application. Edit cells, add rows, or delete them.")
    df = pd.DataFrame(st.session_state.applications, columns=APP_COLUMNS)
    edited = st.data_editor(
        df, num_rows="dynamic", use_container_width=True, hide_index=True, key="tracker",
        column_config={
            "Status": st.column_config.SelectboxColumn(options=STATUSES),
            "Date applied": st.column_config.TextColumn(help="For example, 2026-11-30"),
        },
    )
    st.session_state.applications = edited.fillna("").to_dict("records")
    interviews = int((edited["Status"] == "Interview").sum())
    st.caption(f"{len(edited)} applications · {interviews} interview(s)")


tab_snap, tab_plan, tab_apps = st.tabs(["📊 Snapshot", "🗺️ Plan", "📋 Applications"])
with tab_snap:
    render_snapshot()
with tab_plan:
    render_plan()
with tab_apps:
    render_tracker()
