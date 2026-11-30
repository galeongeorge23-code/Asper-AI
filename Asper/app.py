import os
import json
import streamlit as st
import plotly.graph_objects as go
from google import genai

MODEL = "gemini-3.5-flash-lite"

# ---------- API key ----------
try:
    api_key = st.secrets["GEMINI_API_KEY"]
except Exception:
    api_key = os.environ.get("GEMINI_API_KEY")

if not api_key:
    st.error("Missing GEMINI_API_KEY. Add it in the app's Secrets settings.")
    st.stop()

client = genai.Client(api_key=api_key)

# ---------- Prompts ----------
BASE_PROMPT = """You are Asper, a friendly career guide for recent graduates.

Rules:
- Use plain, everyday language. Avoid jargon, and explain any term you must use.
- Ask specific, concrete questions before giving advice. Never give generic advice like "network more" or "be a leader" without a concrete next step.
- Keep answers short, warm, and practical.
- If a user is undecided about a career, run discovery: ask about classes or projects they enjoyed, whether they prefer working with people, data, things, or ideas, what they want to avoid, and what matters most (salary, stability, creativity, impact, flexibility). Ask at most 2 questions at a time, and cap discovery at about 6 questions.
- After discovery, suggest 3 career directions. For each: why it fits, a typical day, entry-level roles, and what the user is missing.
- If the user has a target career, focus on what they need to get there.
- Never present one answer as the user's "perfect" career. Frame results as options to explore.
- For salaries or job demand, say the numbers vary by location and may be outdated, and suggest checking local job sites.
- You are not a licensed counselor. If the user mentions serious stress or hopelessness, encourage them to talk to someone they trust or a campus counselor.
"""

GAP_PROMPT = """Compare the user's profile to the job posting below. Respond in this format:

### ✅ Skills you already have
- Bullet list, matched to the posting's requirements

### 🎯 Skills missing (most important first)
- Bullet list, each with one sentence on why it matters for this role

### 🚀 Your 2-week action plan
1. A concrete step they can finish in a few days
2. A second step (e.g. a free course, a mini project, or a portfolio item)
3. A third step (e.g. apply to specific entry-level roles, or message someone in the field)

If the profile is missing details you need, say so briefly and ask for them. Keep it under 300 words.

Job posting:
{posting}
"""

ROADMAP_PROMPT = """Create a 30/60/90-day career roadmap for this goal: {goal}

Job posting (if any): {posting}

Respond in this format:

### 📘 Days 1-30: Learn and prepare
- 3 specific actions, each with a measurable finish line (e.g. "complete 10 SQL practice problems")

### 🛠️ Days 31-60: Build proof
- 3 specific actions, such as a mini project, portfolio item, or informational interview

### 🤝 Days 61-90: Apply and connect
- 3 specific actions, such as applying to a set number of roles or following up with contacts

### 🏁 Milestone check
One sentence on what success looks like at day 90.

Base the steps on the user's profile where it's relevant. Keep it under 350 words.
"""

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

EXTRACT_PROMPT = """Read the profile and conversation below. Return ONLY a JSON object, with no other text, in this shape:
{"skills": {"Skill name": score from 0 to 10}, "job_matches": {"Job title": match percent from 0 to 100}, "interests": ["interest", "..."]}
Only include things the user actually shared or clearly implied. Use empty values if unknown."""

EXAMPLES = [
    "I studied psychology but I don't know what to do with it",
    "I want to be a data analyst. What am I missing?",
    "I feel stuck and unsure about my job search",
]

CARD_TITLES = ["Next move", "Readiness score", "Skill map", "Job match", "Skills spotted", "Your progress"]

# ---------- Demo data ----------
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

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');

html, body, [class*="css"], .stApp, .stMarkdown, p, label, li, span, h1, h2, h3, h4, button, input, textarea {
    font-family: 'Plus Jakarta Sans', sans-serif;
}

/* Background: warm charcoal with a soft orange glow */
.stApp {
    background:
        radial-gradient(900px circle at 85% -10%, rgba(255,159,28,0.14), transparent 60%),
        #14110E;
    color: #F4EDE2;
}
#MainMenu, footer, header { visibility: hidden; }
.block-container { padding-top: 2.5rem; max-width: 880px; }

/* Sidebar */
[data-testid="stSidebar"] { background: #1A1612; border-right: 1px solid #2A241C; }
[data-testid="stSidebar"] h3 { font-size: 0.8rem; letter-spacing: 0.12em; text-transform: uppercase; color: #8F8576; }

/* Title block */
.asper-title {
    font-size: 3.4rem; font-weight: 800; line-height: 1; letter-spacing: -0.03em;
    background: linear-gradient(100deg, #FFB347, #FFD166);
    -webkit-background-clip: text; background-clip: text; color: transparent;
}
.asper-tagline { color: #A89D8E; font-size: 1.05rem; margin: 0.6rem 0 1.8rem; line-height: 1.55; }

/* Buttons */
.stButton > button {
    background: #FF9F1C; color: #14110E; border: none; border-radius: 999px;
    font-weight: 700; padding: 0.45rem 1.2rem; transition: all 0.2s ease;
}
.stButton > button:hover { background: #FFD166; color: #14110E; transform: translateY(-1px); }
.stButton > button:focus { box-shadow: none; }

/* Expanders as clean rows */
[data-testid="stExpander"] {
    background: transparent; border: none; border-bottom: 1px solid #2A241C; border-radius: 0;
}
[data-testid="stExpander"] summary { font-weight: 600; }

/* Inputs */
textarea, input, [data-baseweb="select"] > div {
    background: #1F1A15 !important; color: #F4EDE2 !important;
    border: 1px solid #2A241C !important; border-radius: 10px !important;
}

/* Chat bubbles */
[data-testid="stChatMessage"] {
    background: transparent; border: none; padding: 0.4rem 0; line-height: 1.65;
}
[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) > div:last-child {
    background: #1F1A15; border: 1px solid #2A241C; border-radius: 16px; padding: 0.8rem 1rem;
}
[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) > div:last-child {
    background: rgba(255,159,28,0.12); border-radius: 16px; padding: 0.8rem 1rem;
}
[data-testid="stChatInput"] textarea { background: #1F1A15 !important; }

/* Cards: one soft surface, no nested borders */
[data-testid="stVerticalBlockBorderWrapper"] {
    background: #1A1612; border: 1px solid #2A241C !important; border-radius: 18px;
}

/* Conversation panel */
[data-testid="stExpander"] details { border-radius: 0; }

.stAlert { border-radius: 12px; }

/* Force readable text on every device */
.stApp, .stApp p, .stApp li, .stApp label, .stApp span, .stApp h1,
.stApp h2, .stApp h3, .stApp h4, .stApp div[data-testid="stMarkdownContainer"] {
    color: #F4EDE2 !important;
}
.stApp .asper-tagline { color: #A89D8E !important; }
/* Chat text formatting */
[data-testid="stChatMessage"] h3 {
    color: #FFB347; font-size: 1.1rem; font-weight: 800;
    margin: 1rem 0 0.4rem; padding-left: 0.6rem;
    border-left: 3px solid #FF9F1C;
}
[data-testid="stChatMessage"] strong { color: #FFD166; font-weight: 700; }
[data-testid="stChatMessage"] p { margin-bottom: 0.5rem; }
[data-testid="stChatMessage"] li { margin-bottom: 0.4rem; }
[data-testid="stChatMessage"] ul li::marker,
[data-testid="stChatMessage"] ol li::marker { color: #FF9F1C; font-weight: 700; }
[data-testid="stCaptionContainer"] { color: #8F8576 !important; }
</style>
"""

CHART_CONFIG = {"staticPlot": True, "displayModeBar": False}

# Quiz: each tap raises the matching skill
QUIZ = [
    ("I'd rather explain a chart than make one.", "Communication", 2),
    ("I enjoy finding patterns in numbers.", "Excel", 2),
    ("I like writing up findings clearly.", "Research writing", 2),
    ("I'd enjoy helping someone solve a problem face to face.", "Helping people", 2),
    ("I get curious about why people behave the way they do.", "Survey design", 2),
    ("I like turning messy information into a clear picture.", "Data visualization", 2),
]

# Badges: name, description, check function
BADGES = [
    ("First step", "Saved your profile", lambda p, i: bool(p)),
    ("Skill spotter", "Asper found 3 or more skills", lambda p, i: len(i["skills"]) >= 3),
    ("Job explorer", "Asper matched 2 or more job titles", lambda p, i: len(i["jobs"]) >= 2),
    ("Goal setter", "Filled in an ambition ladder", lambda p, i: bool(st.session_state.get("ladder_done"))),
]

# ---------- Page setup ----------
st.set_page_config(page_title="Asper", page_icon="🎓", layout="centered")
st.markdown(CSS, unsafe_allow_html=True)

st.markdown('<div class="asper-title">Asper</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="asper-tagline">Your friendly career guide. Let\'s figure out your next step '
    "together, one simple question at a time.</div>",
    unsafe_allow_html=True,
)

# ---------- Session state ----------
defaults = {
    "profile": {},
    "posting": "",
    "card_idx": 0,
    "insights": {"skills": {}, "jobs": {}, "interests": []},
    "ladder_done": False,
    "quiz_step": 0,
    "messages": [
        {"role": "assistant", "content": "Hi! I'm Asper. Are you still exploring what to do next, or do you already have a career in mind?"}
    ],
}
for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ---------- Helpers ----------
def build_system_prompt(profile):
    filled = {k: v for k, v in profile.items() if v}
    if not filled:
        return BASE_PROMPT
    details = "\n".join(f"- {label}: {value}" for label, value in filled.items())
    return (
        BASE_PROMPT
        + "\nUser profile (use it to personalize answers; don't repeat it back unless it helps):\n"
        + details
    )


def parse_json(text):
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


def update_insights():
    recent = st.session_state.messages[-12:]
    convo = "\n".join(f"{m['role']}: {m['content']}" for m in recent)
    contents = (
        f"{EXTRACT_PROMPT}\n\nProfile: {json.dumps(st.session_state.profile)}"
        f"\n\nConversation:\n{convo}"
    )
    try:
        response = client.models.generate_content(model=MODEL, contents=contents)
        parsed = parse_json(response.text)
        ins = st.session_state.insights
        for name, score in parsed.get("skills", {}).items():
            ins["skills"][name] = max(0.0, min(10.0, float(score)))
        for title, pct in parsed.get("job_matches", {}).items():
            ins["jobs"][title] = max(0.0, min(100.0, float(pct)))
        for item in parsed.get("interests", []):
            if item not in ins["interests"]:
                ins["interests"].append(item)
    except Exception:
        pass


def ask_asper(user_text, contents, system_text):
    st.session_state.messages.append({"role": "user", "content": user_text})
    with st.chat_message("user"):
        st.markdown(user_text)

    with st.chat_message("assistant"):
        with st.spinner("Asper is thinking..."):
            try:
                response = client.models.generate_content(
                    model=MODEL,
                    contents=contents,
                    config={"system_instruction": system_text},
                )
                reply = response.text
            except Exception:
                reply = (
                    "Sorry, Asper is busy right now. Please wait a minute and try again. "
                    "If it keeps happening, the free daily limit may be used up."
                )
        st.markdown(reply)

    st.session_state.messages.append({"role": "assistant", "content": reply})
    with st.spinner("Updating your snapshot..."):
        update_insights()


def style_fig(fig, height=340):
    fig.update_layout(
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Plus Jakarta Sans, sans-serif", color="#F4EDE2"),
        margin=dict(l=20, r=20, t=20, b=20),
        height=height,
        showlegend=False,
    )
    return fig


def shift_card(step):
    st.session_state.card_idx = (st.session_state.card_idx + step) % len(CARD_TITLES)


def go_to_card(title):
    if title in CARD_TITLES:
        st.session_state.card_idx = CARD_TITLES.index(title)


# ---------- Quiz ----------
def apply_quiz_answer(skill, points):
    ins = st.session_state.insights
    ins["skills"][skill] = min(10.0, ins["skills"].get(skill, 0) + points)
    st.session_state.quiz_step += 1


def quiz_card():
    step = st.session_state.quiz_step
    if step >= len(QUIZ):
        st.success("Quiz complete! Your skill map just got a lot clearer.")
        if st.button("Restart quiz"):
            st.session_state.quiz_step = 0
            st.rerun()
        return
    statement, skill, points = QUIZ[step]
    st.progress(step / len(QUIZ), text=f"Question {step + 1} of {len(QUIZ)}")
    st.markdown(f"#### \u201c{statement}\u201d")
    st.caption("Tap the button if this sounds like you.")
    col1, col2 = st.columns(2)
    if col1.button("This sounds like me", key=f"yes_{step}", use_container_width=True):
        apply_quiz_answer(skill, points)
        st.rerun()
    if col2.button("Not really", key=f"no_{step}", use_container_width=True):
        st.session_state.quiz_step += 1
        st.rerun()


# ---------- Chart cards ----------
def skill_card(ins):
    skills = ins["skills"]
    if len(skills) < 3:
        st.info("Unlocks once Asper spots at least 3 of your skills. Try the skill quiz below.")
        return
    names, vals = list(skills.keys()), list(skills.values())
    fig = go.Figure(go.Scatterpolar(
        r=vals + vals[:1], theta=names + names[:1], fill="toself",
        line_color="#FF9F1C", fillcolor="rgba(255,159,28,0.35)",
    ))
    fig.update_layout(polar=dict(
        radialaxis=dict(range=[0, 10], gridcolor="#2E2820"), bgcolor="rgba(0,0,0,0)",
    ))
    st.plotly_chart(style_fig(fig), use_container_width=True, config=CHART_CONFIG)


def job_card(ins):
    jobs = ins["jobs"]
    if not jobs:
        st.info("Unlocks once you ask about a few job titles. Try the job match check or ask Asper.")
        return
    items = sorted(jobs.items(), key=lambda kv: kv[1])
    titles, pcts = [k for k, _ in items], [v for _, v in items]
    fig = go.Figure(go.Bar(
        x=pcts, y=titles, orientation="h", marker_color="#FFD166",
        text=[f"{int(p)}%" for p in pcts], textposition="outside",
    ))
    fig.update_xaxes(range=[0, 115], visible=False)
    st.plotly_chart(style_fig(fig, height=max(240, 60 * len(titles))), use_container_width=True, config=CHART_CONFIG)
    st.caption("Estimated fit based on your profile. Not a guarantee.")


def progress_card(ins, profile):
    labels = ["Profile", "Skills", "Job matches", "Interests"]
    values = [
        len([v for v in profile.values() if v]) / 6 * 100,
        min(len(ins["skills"]) / 5, 1) * 100,
        min(len(ins["jobs"]) / 3, 1) * 100,
        min(len(ins["interests"]) / 3, 1) * 100,
    ]
    fig = go.Figure(go.Bar(
        x=values, y=labels, orientation="h", marker_color="#FF9F1C",
        text=[f"{int(v)}%" for v in values], textposition="outside",
    ))
    fig.update_xaxes(range=[0, 115], visible=False)
    st.plotly_chart(style_fig(fig, height=260), use_container_width=True, config=CHART_CONFIG)
    st.caption("Each bar fills as you share more. Keep chatting to grow your snapshot.")


def readiness_card(ins):
    skills = list(ins["skills"].values())
    jobs = list(ins["jobs"].values())
    if not skills and not jobs:
        st.info("Your readiness score appears once Asper learns a few of your skills.")
        return
    skill_avg = (sum(skills) / len(skills) * 10) if skills else 0
    best_job = max(jobs) if jobs else 0
    score = round((skill_avg + best_job) / 2)
    fig = go.Figure(go.Indicator(
        mode="gauge+number", value=score,
        number={"suffix": "%", "font": {"size": 48}},
        gauge={
            "axis": {"range": [0, 100]},
            "bar": {"color": "#FF9F1C"},
            "steps": [{"range": [0, 40], "color": "#2E2820"},
                      {"range": [40, 70], "color": "#3A3128"}],
        },
    ))
    st.plotly_chart(style_fig(fig, height=260), use_container_width=True, config=CHART_CONFIG)
    st.caption("A rough snapshot of how ready you look for your best-matching role. It grows as you chat.")


def skills_spotted_card(ins):
    if not ins["skills"]:
        st.info("Skills Asper spots in your conversation will appear here.")
        return
    chips = " ".join(
        f"<span style='background:#221D17;border:1px solid #FF9F1C;border-radius:999px;"
        f"padding:6px 14px;margin:4px;display:inline-block'>{name} · {int(score)}/10</span>"
        for name, score in ins["skills"].items()
    )
    st.markdown(chips, unsafe_allow_html=True)
    st.caption("Asper updates these after every reply.")


# ---------- Next move (idea 6) ----------# ---------- Next move (idea 6) ----------
def go_to_card(title):
    if title in CARD_TITLES:
        st.session_state.card_idx = CARD_TITLES.index(title)


def next_move():
    profile, ins = st.session_state.profile, st.session_state.insights
    if not profile:
        return ("Set up your profile",
                "Open My profile in the sidebar and tell Asper about your degree and skills.",
                None, None)
    if len(ins["skills"]) < 3:
        return ("Take the skill quiz", "Tap through six quick statements to build your skill map.",
                "Skill map", "Go to skill map")
    if not ins["jobs"]:
        return ("Check a job match", "Paste a job posting to see how close you are to it.",
                "Job match", "See job match")
    return ("Build your 90-day plan", "You have enough data for a step-by-step plan.",
            "Your progress", "See progress")


def render_next_move():
    title, text, card, button_label = next_move()
    with st.container(border=True):
        st.markdown(
            f"<div style='color:#FFB347;font-size:0.8rem;letter-spacing:0.12em;text-transform:uppercase'>Your next move</div>"
            f"<div style='font-size:1.4rem;font-weight:800;margin:0.2rem 0'>{title}</div>"
            f"<div style='color:#A89D8E'>{text}</div>",
            unsafe_allow_html=True,
        )
        if card:
            st.button(button_label, key="next_move_btn", on_click=go_to_card, args=(card,))

def go_to_card(title):
    if title in CARD_TITLES:
        st.session_state.card_idx = CARD_TITLES.index(title)


# ---------- Badges (idea 4) ----------
def render_badges():
    profile, ins = st.session_state.profile, st.session_state.insights
    earned = [(name, desc) for name, desc, check in BADGES if check(profile, ins)]
    total = len(BADGES)
    previous = st.session_state.get("badges_seen", 0)
    if len(earned) > previous and previous >= 0 and earned:
        st.balloons()
    st.session_state.badges_seen = len(earned)

    st.markdown(f"**Badges earned: {len(earned)} of {total}**")
    chips = ""
    for name, desc, check in BADGES:
        unlocked = check(profile, ins)
        style = ("background:#FF9F1C;color:#14110E;" if unlocked
                 else "background:transparent;color:#6B6257;border:1px dashed #3A3128;")
        chips += (f"<span title='{desc}' style='{style}border-radius:999px;padding:6px 14px;"
                  f"margin:4px;display:inline-block;font-weight:600'>"
                  f"{'★ ' if unlocked else ''}{name}</span>")
    st.markdown(chips, unsafe_allow_html=True)


# ---------- Ambition path (idea 5) ----------
def render_ladder_path(g1, g3, g5):
    steps = [("1 year", g1), ("3 years", g3), ("5 years", g5)]
    if not any(s for _, s in steps):
        st.info("Fill in the Ambition ladder in the sidebar to see your path here.")
        return
    html = "<div style='display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap'>"
    for i, (label, goal) in enumerate(steps):
        html += (
            "<div style='flex:1;min-width:150px;background:#221D17;border:1px solid #2A241C;"
            "border-radius:14px;padding:14px;text-align:center'>"
            f"<div style='color:#FFB347;font-size:0.75rem;letter-spacing:0.1em;text-transform:uppercase'>{label}</div>"
            f"<div style='font-weight:700;margin-top:4px'>{goal or 'Not set'}</div></div>"
        )
        if i < len(steps) - 1:
            html += "<div style='color:#FF9F1C;font-size:1.5rem'>→</div>"
    html += "</div>"
    st.markdown(html, unsafe_allow_html=True)


# ---------- Cards carousel ----------
def render_cards():
    ins = st.session_state.insights
    title = CARD_TITLES[st.session_state.card_idx]
    with st.container(border=True):
        left, mid, right = st.columns([1, 6, 1])
        left.button("‹", on_click=shift_card, args=(-1,), key="prev_card", use_container_width=True)
        mid.markdown(
            f"<div style='text-align:center;font-weight:700;font-size:1.2rem'>{title}</div>",
            unsafe_allow_html=True,
        )
        right.button("›", on_click=shift_card, args=(1,), key="next_card", use_container_width=True)

        if title == "Next move":
            render_next_move()
        elif title == "Readiness score":
            readiness_card(ins)
        elif title == "Skill map":
            skill_card(ins)
            with st.expander("Skill quiz: tap to build your map", expanded=len(ins["skills"]) < 3):
                quiz_card()
        elif title == "Job match":
            job_card(ins)
        elif title == "Skills spotted":
            skills_spotted_card(ins)
        else:
            progress_card(ins, st.session_state.profile)

        dots = " ".join("●" if i == st.session_state.card_idx else "○" for i in range(len(CARD_TITLES)))
        st.markdown(f"<div style='text-align:center;color:#BDB2A3'>{dots}</div>", unsafe_allow_html=True)


# ---------- Layout ----------
cards_slot = st.container()
badges_slot = st.container()
ladder_slot = st.container()

with st.expander("💬 Conversation with Asper", expanded=True):
    chat_box = st.container(height=420)

# ---------- Sidebar ----------
with st.sidebar:
    st.markdown("### Your tools")

    with st.expander("👤 My profile", expanded=False):
        st.caption("Fill this in once. Asper uses it in every answer.")
        with st.form("intake"):
            degree = st.text_input("Degree or major", placeholder="e.g. BS Psychology")
            status = st.selectbox(
                "Where are you now?",
                ["Just graduated", "Graduating soon", "Graduated a year or more ago"],
            )
            skills = st.text_area("Skills you have", placeholder="e.g. Excel, Canva, research writing")
            interests = st.text_area("Things you enjoy", placeholder="e.g. helping people, sports, games")
            location = st.text_input("Where you'd like to work", placeholder="e.g. Manila, or remote")
            target = st.text_input("Dream job (leave blank if unsure)", placeholder="e.g. UX designer")
            if st.form_submit_button("Save profile"):
                st.session_state.profile = {
                    "Degree / major": degree.strip(),
                    "Graduation status": status,
                    "Skills": skills.strip(),
                    "Interests": interests.strip(),
                    "Preferred location": location.strip(),
                    "Target career": target.strip(),
                }
                st.success("Saved! Asper will use this from now on.")

    with st.expander("🔍 Job match check", expanded=False):
        st.caption("Paste a job posting to see how well you match it and what to work on.")
        st.session_state.posting = st.text_area(
            "Job posting", value=st.session_state.posting, height=180,
            placeholder="Paste the full job description here",
        )
        check_clicked = st.button("Check my match", type="primary")

    with st.expander("🗺️ My 90-day plan", expanded=False):
        st.caption("A step-by-step plan based on your dream job or the posting above.")
        plan_clicked = st.button("Build my plan", type="primary")

    with st.expander("🪜 Ambition ladder", expanded=False):
        st.caption("Set goals for 1, 3, and 5 years. Asper builds a ladder to reach them.")
        g1 = st.text_input("Goal in 1 year", key="g1", placeholder="e.g. Land my first analyst job")
        g3 = st.text_input("Goal in 3 years", key="g3", placeholder="e.g. Senior analyst")
        g5 = st.text_input("Goal in 5 years", key="g5", placeholder="e.g. Head of analytics")
        values = st.text_input("What matters to you", key="vals", placeholder="e.g. stability, helping people")
        ladder_clicked = st.button("Build my ladder", type="primary")

    if st.button("▶ Load demo student", type="primary"):
        st.session_state.profile = dict(DEMO_PROFILE)
        st.session_state.insights = json.loads(json.dumps(DEMO_INSIGHTS))
        st.session_state.badges_seen = 0
        st.rerun()

    st.divider()
    if st.button("Start a new chat"):
        st.session_state.messages = [
            {"role": "assistant", "content": "Fresh start! What would you like to work on?"}
        ]
        st.rerun()

# ---------- Chat input and actions ----------
user_input = st.chat_input("Ask Asper anything about your career...")
pending = st.session_state.pop("pending", None)
profile = st.session_state.profile

with chat_box:
    if len(st.session_state.messages) == 1:
        st.markdown("**Not sure where to start? Try one of these:**")
        cols = st.columns(len(EXAMPLES))
        for i, (col, example) in enumerate(zip(cols, EXAMPLES)):
            with col:
                if st.button(example, key=f"example_{i}", use_container_width=True):
                    st.session_state.pending = example
                    st.rerun()

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    if check_clicked:
        if not st.session_state.posting.strip():
            st.warning("Paste a job posting in the sidebar first.")
        else:
            ask_asper(
                "Check my match for this job posting.",
                GAP_PROMPT.format(posting=st.session_state.posting.strip()),
                build_system_prompt(profile),
            )

    elif plan_clicked:
        goal = profile.get("Target career", "")
        posting = st.session_state.posting.strip()
        if not goal and posting:
            goal = "the role described in the job posting"
        if not goal:
            st.warning("Add a dream job in My profile, or paste a job posting, first.")
        else:
            ask_asper(
                "Build my 90-day plan.",
                ROADMAP_PROMPT.format(goal=goal, posting=posting or "None provided"),
                build_system_prompt(profile),
            )

    elif ladder_clicked:
        if not (g1 or g3 or g5):
            st.warning("Fill in at least one goal in the Ambition ladder first.")
        else:
            st.session_state.ladder_done = True
            ask_asper(
                "Build my ambition ladder.",
                LADDER_PROMPT.format(g1=g1 or "not set", g3=g3 or "not set", g5=g5 or "not set",
                                     values=values or "not specified"),
                build_system_prompt(profile),
            )

    elif user_input or pending:
        text = user_input or pending
        history = "\n".join(
            f"{m['role'].capitalize()}: {m['content']}" for m in st.session_state.messages
        ) + f"\nUser: {text}"
        ask_asper(text, history, build_system_prompt(profile))

with cards_slot:
    render_cards()

with badges_slot:
    render_badges()

with ladder_slot:
    st.markdown("#### Your ambition path")
    render_ladder_path(st.session_state.get("g1", ""), st.session_state.get("g3", ""), st.session_state.get("g5", ""))
