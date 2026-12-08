import tomllib
from pathlib import Path

import pytest

from agent.filters import full_filter, required_years
from agent.models import Job
from agent.sources.dou import parse_title
from agent.store import decrypt, encrypt

CFG = tomllib.loads((Path(__file__).parent.parent / "config.toml").read_text(encoding="utf-8"))


def job(title, text="", **kw):
    return Job(id="t:1", source="test", title=title, url="https://x", text=text, **kw)


@pytest.mark.parametrize(
    "title,text,kw",
    [
        ("Junior Python Developer", "Remote. 1+ year of experience.", {}),
        ("Middle React Developer", "Офіс у Дніпрі", {}),
        ("Strong Junior Full-Stack JS Developer (React + Node.js)", "", {"remote": True}),
        ("Junior+ Developer (PHP або React)", "віддалено", {}),
        ("Software Engineer", "We use Python and FastAPI. Remote.", {}),
        ("Python Developer", "", {"location": "Дніпро", "remote": False}),
        ("Frontend Developer", "English B2. Remote", {}),
        ("Python Developer", "Over 15 years of experience on the market. Requirements: 2+ years with Django", {}),
    ],
)
def test_accepts(title, text, kw):
    assert full_filter(job(title, text, **kw), CFG) is None


@pytest.mark.parametrize(
    "title,text,kw,why",
    [
        ("Senior Python Developer", "remote", {}, "senior"),
        ("Java Developer", "remote", {}, "java"),
        ("Vue Frontend Developer", "remote", {}, "vue"),
        ("Python Developer", "", {"location": "Київ", "remote": False}, "office"),
        ("Python Developer", "Офіс у Львові, гібрид", {}, "office"),
        ("Python Developer", "remote, 4+ years of commercial experience", {}, "years"),
        ("React Developer", "remote. English: C1", {}, "english"),
        ("Technical Support Engineer", "javascript basics, remote", {}, "support"),
        ("Technical Integrator", "knowledge of javascript, remote", {}, "generic-only"),
    ],
)
def test_rejects(title, text, kw, why):
    assert full_filter(job(title, text, **kw), CFG) is not None, why


def test_years_parsing():
    assert required_years(job("x", "Requirements: від 2 років комерційного досвіду")) == 2
    assert required_years(job("x", "1.5+ years of experience with React")) == 1.5
    assert required_years(job("x", "We are on the market for 12 years")) is None


def test_dou_title():
    assert parse_title("Python Full-Stack Developer в Rangein, $1000–3000, віддалено") == (
        "Python Full-Stack Developer", "Rangein", "$1000–3000", "віддалено",
    )
    assert parse_title("Python engineer в ViyarTech, Київ") == ("Python engineer", "ViyarTech", "", "Київ")


def test_encrypt_roundtrip():
    data = {"jobs": [{"title": "Тест ✓"}]}
    blob = encrypt(data, "pw")
    assert decrypt(blob, "pw") == data
    with pytest.raises(Exception):
        decrypt(blob, "wrong")


# ---------- extraction and location ----------
from agent.extract import contact, requirements, summary  # noqa: E402
from agent.sources import remote_flag  # noqa: E402

SAMPLE = """Ми продуктова компанія, що робить сервіс для логістики. Шукаємо розробника в команду платформи.
Обов'язки:
- Розробка API
Вимоги:
- 1+ рік комерційного досвіду з Python
- Django або FastAPI
- English B1+
Ми пропонуємо:
- Віддалену роботу"""


def test_requirements_section():
    assert requirements(SAMPLE) == ["1+ рік комерційного досвіду з Python", "Django або FastAPI", "English B1+"]


def test_summary_stops_before_sections():
    s = summary(SAMPLE)
    assert s.startswith("Ми продуктова компанія") and "Розробка API" not in s


def test_contact_for_telegram_posts():
    assert contact("CV: hr@company.ua", "chan") == "mailto:hr@company.ua"
    assert contact("Пиши @recruiter_anna", "chan") == "https://t.me/recruiter_anna"
    assert contact("Підписуйтесь @chan", "chan") == ""


@pytest.mark.parametrize("loc,wp,expected", [
    ("Remote (Ukraine)", None, True),
    ("Ukraine", None, None),
    ("Europe; Ukraine", None, None),
    ("Kyiv", None, False),
    ("New York", None, False),
    ("Kyiv", "remote", True),
])
def test_remote_flag(loc, wp, expected):
    assert remote_flag(loc, wp) is expected


def test_company_city_office_rejected_dnipro_ok():
    assert full_filter(job("Junior Python Developer", "", location="Kyiv", remote=False), CFG)
    assert full_filter(job("Junior Python Developer", "", location="Dnipro", remote=False), CFG) is None


def test_telegram_service_ads_and_cvs_rejected():
    ad = Job(id="tg:x/1", kind="telegram", source="tg", title="🐍 PYTHON-РОЗРОБКА", url="u",
             text="🐍 PYTHON-РОЗРОБКА\nПропоную допомогу зі створенням Python-проєктів. Remote")
    cv = Job(id="tg:x/2", kind="telegram", source="tg", title="#резюме #cv #nodejs", url="u",
             text="#резюме #cv #nodejs\nNode.js developer, 2 years. Remote")
    vacancy = Job(id="tg:x/3", kind="telegram", source="tg", title="Junior Python Developer", url="u",
                  text="Junior Python Developer\n📍 Remote\nВимоги: 1+ рік з Django")
    assert full_filter(ad, CFG) and full_filter(cv, CFG)
    assert full_filter(vacancy, CFG) is None


def test_analyst_with_python_in_text_rejected():
    assert full_filter(job("Business Analyst", "SQL, Python is a plus. Remote"), CFG)


def test_telegram_first_line_parsing():
    from agent.sources.telegram import parse_first_line
    assert parse_first_line("👤Junior Python Developer") == ("Junior Python Developer", "", "")
    assert parse_first_line("FRONTEND ENGINEER | REMOTE GLOBAL| PAYPAL #remote https://teletype.in/x") == (
        "FRONTEND ENGINEER", "REMOTE GLOBAL", "PAYPAL",
    )


def test_experience_limit_two_years():
    assert CFG["filters"]["max_years"] == 2
    assert full_filter(job("Python Developer", "Remote. 2+ years of commercial experience"), CFG) is None
    assert full_filter(job("Python Developer", "Remote. 3+ years of commercial experience"), CFG)
