<div align="center">

<img src="assets/lex-tg-icon.svg" width="112" height="112" alt="הסמל של Lex-TG">

# Lex-TG

**בוט לניהול קבוצות וערוצים בטלגרם.**

אפשר להגדיר הגנות, תזמונים ואוטומציות לפרסום דרך פאנל ניהול פרטי בטלגרם.

[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](#-צעדים-ראשונים)
[![Telegram](https://img.shields.io/badge/Telegram-Bot-229ED9?logo=telegram&logoColor=white)](#-צעדים-ראשונים)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](README.md#deployment)
[![PostgreSQL and SQLite](https://img.shields.io/badge/Database-PostgreSQL%20%7C%20SQLite-4169E1?logo=postgresql&logoColor=white)](#-צעדים-ראשונים)
[![Checked with Ruff](https://img.shields.io/badge/Lint-Ruff-261230?logo=ruff&logoColor=white)](README.md#development)

[English](README.md) · [צעדים ראשונים](#-צעדים-ראשונים)

</div>

---

## ✨ יכולות מרכזיות

- 🛡️ **ניהול מתוחכם (Moderation)**: שליטה מלאה על חסימות, הרחקות והשתקות עם אפשרות להגדרת זמני תפוגה גמישים.
- 🔒 **נעילות דינמיות**: אפשרות לחסום באופן מיידי שליחת טקסט, מדיה, סטיקרים, קישורים או פקודות בוט.
- ⚡ **עוזר AI מובנה**: אינטגרציה חלקה עם Google Gemini ו-OpenAI למתן מענה חכם והפעלה אוטומטית בתוך הקבוצה.
- 🌊 **הגנה מהצפות ומתקפות (Flood & Raid)**: מנגנונים חכמים להגבלת קצב ושמירה על יציבות הקבוצה אל מול ספאם ומתקפות בוטים.
- 🌍 **לוקליזציה מלאה (i18n)**: תמיכה ביותר מ-20 שפות שונות המנוהלות דרך מערכת תרגום מרכזית אחת.
- 🎛️ **פאנל ניהול (Admin Panel) מתקדם**: ממשק משתמש אינטואיטיבי המבוסס על כפתורי תגובה (Callback) לניהול הגדרות הקבוצה בקלות.
- 🧩 **ארכיטקטורה 'שטוחה'**: מערכת פלאגינים אופטימלית וקלה לתחזוקה, שבה כל יכולת מרוכזת בקובץ אחד (Flattened).

---

## 🛠️ Stack טכנולוגי

| שכבה                    | טכנולוגיה                                                                                |
| :---------------------- | :--------------------------------------------------------------------------------------- |
| **לקוח ליבה**           | [Pyrogram](https://docs.pyrogram.org/) (Async MTProto)                                   |
| **בסיס נתונים**         | [PostgreSQL](https://www.postgresql.org/) (דרך [asyncpg](https://github.com/MagicStack/asyncpg))                |
| **מערכת מיגרציות**      | [Alembic](https://alembic.sqlalchemy.org/) (מעברי סכמה אסינכרוניים)                     |
| **ניהול חבילות**        | [uv](https://astral.sh/uv/) (מהירות שיא ובידוד סביבות עבודה)                             |
| **בטיחות טיפוסים**      | [Mypy](https://mypy-lang.org/) (אכיפת סוגים קפדנית ללא פשרות)                            |

---

## 🚀 צעדים ראשונים

### 1. התקנת `uv`

הפרויקט עושה שימוש ב-`uv` לצורך ניהול מהיר של תלויות וסביבות וירטואליות מבודדות.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. הגדרת הסביבה

שכפלו את הפרויקט וסנכרנו את התלויות:

```bash
uv sync
cp .env.example .env
```

> [!IMPORTANT]
> הקפידו למלא את המפתחות `API_ID`, `API_HASH`, ו-`BOT_TOKEN` בקובץ ה-`.env`. ניתן גם לשנות את שם הבוט הגלובלי (`BOT_NAME`) בתוך `src/config.py`.

### 3. הרצת הבוט

```bash
uv run bot
```

## 🛳️ פריסה (Deployment)

### אפשרות 1: Railway (מומלץ)
הדרך הקלה ביותר להריץ את הבוט 24/7.
1. לחצו על **New Project** בלוח הבקרה של Railway.
2. בחרו את המאגר (Repository) שלכם.
3. הוסיפו בסיס נתונים **PostgreSQL**.
4. עקבו אחר המדריך ב-[RAILWAY_GUIDE.md](RAILWAY_GUIDE.md) להגדרת משתנים ו-Volumes.

### אפשרות 2: Docker (עצמאי)
ודאו שמותקנים אצלכם Docker ו-Docker Compose בשרת (VPS).

1. **הגדרה**:
   ```bash
   bash scripts/deploy_vps.sh
   ```
2. **ניהול**:
   - צפייה בלוגים: `docker compose logs -f`
   - עצירת הבוט: `docker compose down`
   - הפעלת הבוט: `docker compose up -d`

---

## 🏗️ פיתוח ובקרת איכות

אנו מחויבים לסטנדרטים גבוהים במיוחד של איכות קוד.

### 🔍 בדיקות סטטיות (Static Analysis)

```bash
uv run lint         # בדיקות לינטינג מהירות בעזרת Ruff
uv run fmt          # עיצוב (Formatting) קוד אוטומטי
uv run typecheck    # בדיקת סוגים קפדנית עם MyPy
```

### 🌐 ניהול תרגומים (Localization)

כלי התרגום שלנו שומר על סנכרון מלא בין כל השפות:

```bash
uv run translate    # עדכון כל קבצי השפות מתוך en.json
```

### 🧪 בדיקות יחידה (Testing)

```bash
uv run test         # הרצת סוויטת בדיקות מלאה (pytest-asyncio)
```

### 🗄️ מיגרציות בסיס נתונים
ודאו תמיד שסכמת בסיס הנתונים שלכם מעודכנת:
```bash
uv run migrate      # עדכון לגרסת הסכמה האחרונה (alembic)
```

---

## 🏛️ מבנה הפרויקט

```text
├── src/
│   ├── core/           # אתחול הבוט וניהול הלקוח (Client)
│   ├── plugins/        # מערכת הפלאגינים המודולרית
│   │   ├── admin_panel/ # מנוע ההגדרות הוויזואלי
│   │   ├── ai_assistant/ # שכבת הבינה המלאכותית
│   │   ├── scheduler/   # ניהול משימות מתוזמנות
│   │   └── ...         # מעל 30 פלאגינים בפורמט 'שטוח'
│   ├── repository/     # שכבת הנתונים (SQLAlchemy)
│   ├── locales/        # קבצי תרגום ובינלאומיות (.json)
│   └── utils/          # כלי עזר (הרשאות, מטמון, תרגום)
├── scripts/            # כלי עזר לאוטומציה ותרגום
└── tests/              # בדיקות מקיפות לכל חלקי המערכת
```

---

## 💎 סטטוס הפרויקט: הקשחה ושיפור ביצועים

Lex הועבר באופן מלא ל**שכבת מטמון פייתון טהורה**, מה שמאפשר לנו לוותר על תלויות חיצוניות דוגמת Redis, לצמצם את זמני השהייה ולפשט את תהליך הפריסה. אנו מקפידים על **100% כיסוי סוגים** בכל רכיבי הליבה.

> [!NOTE]
> אנחנו תמיד שמחים לתרומות קוד! אנא ודאו שכל בקשת מיזוג (PR) עוברת בהצלחה את הבדיקות `uv run lint` ו-`uv run typecheck` לפני ההגשה.
