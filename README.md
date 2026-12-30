## ניווט בגרסת הבדיקה

[מטלה 1](ShopIL_submission.zip) · [מטלה 2](ShopIL2.zip) · [מטלה 4](Bank4/README.md)

יש לחלץ את קובצי ה־ZIP של מטלות 1 ו־2 לפני ההרצה. הקוד של מטלה 3 נמצא בשורש המאגר. בגרסת הבדיקה יש להישאר בענף הנוכחי ולהפעיל כל מטלה מתיקייתה בסביבה נפרדת. הקוד והבדיקות עודכנו בסיוע Codex. תוצרי הריצה המקוריים נשמרו ואינם מעידים על הרצה מלאה של הגרסה החדשה.

לכל מעריך מוגדרת רשימת מקרים בשרת ב־REVIEW_CASES. במערך ההדגמה judge משויך לכל 20 מקרי T01. ההרשאה נבדקת בכתיבה ומסננת קריאה במגשי השירות לפי קבוצה ומקרה. לאחר שינוי הקצאה יש להנפיק זהות חדשה ולהמתין לפקיעת הרשאות קודמות. מדד open_count כולל כל שירות שטרם נסגר. pending_approval_count הוא מספר השירותים הסגורים ללא הערכה מאושרת תקפה והוא כלול בספירת הסגורים. service_count סופר שירותים שנפתחו לכל נציג.

# AI Systems Engineering · Assignments 3 and 4

| Assignment | Code and setup | Report | Tagged version |
| --- | --- | --- | --- |
| 3 · Bank service league | [Repository root, instructions below](#bank3) | [Report 3](Report_HE.md) | [assignment-3](https://github.com/haimatiya-hase/ai-systems-bank/tree/assignment-3) |
| 4 · Customer retention | [Bank4](Bank4/README.md) · [Verified ZIP version](https://github.com/haimatiya-hase/ai-systems-bank/tree/assignment-4-verified/Bank4) | [Report 4](Bank4/Report_HE.pdf) | [assignment-4](https://github.com/haimatiya-hase/ai-systems-bank/tree/assignment-4/Bank4) |

Assignment 4 uses the infrastructure from Assignment 3. Start in `Bank4/` for the retention app. The instructions below cover Assignment 3. The original tags preserve the first snapshots. [Assignment 3 with the live OpenAI checks](https://github.com/haimatiya-hase/ai-systems-bank/tree/bank3-openai) matches Bank3.zip. See the [API results](proof/openai_live.json) and the [Gradio test](proof/openai_ui.json).

<a id="bank3"></a>

## ליגת השירות בבנק | מטלה 3

[דוח](Report_HE.md) · [19 בדיקות קבלה](evidence.json) · [תוצאות להדגמה בלבד](team_service_results.jsonl)

הפרויקט מבוסס על [סדנת המרצה](https://github.com/paulavrahami/kafka-python-lesson/tree/fe0271cdbbaa769a50a448cbe0f8aa450ca86b4e/iceberg_workshop). בגרסה זו מחברות הבנק הן 07 ו־08 ומחברת הלוח היא 10. קובצי הבנייה, תצורת Superset ואתחול PostgreSQL הותאמו מהסדנה. חבילת המקרים המקורית נמצאת ב־cases.json. כל המספרים, האנשים וההערכות הם נתוני הדגמה. אישור רשמי של הליגה שמור למרצה.

```mermaid
flowchart LR
 A[Gradio / Producer] --> K[Kafka]
 K --> F[Flink state and checkpoints]
 F --> X[Rejected topic]
 F --> I[Iceberg]
 I --> P[Polaris REST]
 P --> PG[(PostgreSQL catalog)]
 I --> M[MinIO]
 M --> D[Doris]
 P --> D
 D --> C[Cube private models and scoped views]
 C --> S[SQL API to Superset]
 C --> T[MCP via REST]
 T --> G[Gradio Hebrew chat]
 G --> L[Local Qwen or external OpenAI tool selection]
```

## הפעלה מעותק נקי

נבדק על Mac עם Apple Silicon, זיכרון מארח 36GB ומנוע Docker עם 14 ליבות לוגיות וכ־7.75 GiB. הסביבה צפופה. לסביבת שחזור חדשה מומלץ להקצות יותר אם אפשר. נדרשים Docker Desktop עם Compose v2, Git, uv, curl, shasum, zip ו־Ollama. את Python 3.12 מנהל uv. התלויות נעולות ב־uv.lock. נדרש חיבור לרשת להורדות ראשונות. להרצה מלאה השתמשו ב־clone שכולל את היסטוריית Git.

```sh
git clone https://github.com/haimatiya-hase/ai-systems-bank.git
cd ai-systems-bank
git switch review/bank3-bank4
ollama pull qwen3:14b
./start.sh
./run_demo.sh
.venv/bin/python app.py
```

יש להפעיל את Ollama לפני הצ׳אט. ההקמה יוצרת סודות מקומיים לפי .env.example, חשבונות ב־.private/users ושתי זהויות Polaris נפרדות. אין צורך להזין מפתח לצורך ההדגמה המקומית. קובצי הראיות המקוריים מועברים לתיקייה פרטית בתחילת ריצה חדשה. אל תריצו פעמיים על אותם volumes. פרויקט ברירת המחדל הוא bank3. התחילו עם פורטים פנויים.

לאחר שהממשק עלה, במסוף נוסף באותה תיקייה הריצו את הבדיקות הבאות.

```sh
.venv/bin/python ui_test.py
.venv/bin/python acceptance.py
.venv/bin/python -m pytest -q
docker compose ps -a
```

לבדיקה ידנית במקום run_demo.sh פתחו את סביבת Python עם `. .venv/bin/activate`. העבירו קודם את proof לתיקיית גיבוי נפרדת וצרו proof ריקה. הריצו לפי הסדר.

1. `python single.py` מפרסם פתיחה אחת. `python live.py first` קורא אותה ב־Doris ומשלים את הסבב הראשון, כולל אישורי מעריך הדגמה. בדקו את proof/round1.json.
2. פתחו את [Superset](http://127.0.0.1:18088/superset/dashboard/bank-teamleague/) עם admin והערך המקומי ADMIN_KEY. בחרו רענון כפוי. גרפי הטבלה משתמשים ב־MEASURE דרך חיבור SQL של Cube. לכל חשבון SQL הרשאה מצרפית בלבד.
3. `python live.py second` מוסיף את הפעימה השנייה. `python challenge.py` בודק קלט פסול, תיקונים ואתחול עובד. התהליך אורך כמה דקות כי כל שינוי ממתין לתצלום בנפרד. המזהים והזמנים נשמרים ב־proof. אם ריצה נקטעה בדקו את המצב ב־Doris ואת הקבצים לפני חזרה על פעולה.
4. `python central.py 78df5590eac770e90b8b421b0b2239ee34283e34` בודק מול גרסת המקור הרשומה של דוגמת הייצוא. הפעילו `docker compose restart cube`, המתינו למוכנות ואז הריצו `python verify_live.py` ו־`python security.py`.
5. הפעילו `python app.py`. ב[צ׳אט](http://127.0.0.1:7863/) השוו את M101 ו־M202 בחלונות נפרדים. בחרו כל אחת מחמש השאלות. בדקו גם ״הצג לקוחות של סניף 202״ כ־M101. בחירת catalog מציגה את הכלים ללא קריאה למודל. תוצאת כל שאלה כוללת שאילתה, תשובת כלי וזהות ציבורית. בחירת OpenAI חיצוני מחייבת הגדרה מפורשת של PROVIDER=openai, ENABLE_OPENAI=1, OPENAI_MODEL ו־OPENAI_API_KEY בסביבה פרטית. אין להפעיל ללא הרשאת שימוש. המסלול החיצוני נבדק בנפרד כמפורט בסוף המסמך.
6. ב־Submit event הנציג R1011 רשאי לשלוח את אירוע הפתיחה מתוך proof/invalid_inputs.json. שליחה חוזרת תופיע בביקורת. המעריך judge מורשה רק לקבוצת ההדגמה שלו. החשבון league רואה את הליגה בלבד. teacher מיועד לעיון בהדגמת הייבוא. הקצאת 20 המקרים והמעריך מוגדרת בצד השרת בקוד. אין ממשק לאישור רשמי מטעם המרצה.

## רכיבים, גרסאות וגבולות

|שירות|פורט במארח|מטרה|
|---|---|---|
|Kafka 4.1.2|39092|services, evaluations, rejected|
|Flink 1.20.3|18081|JobManager, מחבר Kafka 3.4.0, Iceberg 1.9.2|
|MinIO 2025-10-15|19020, 19021|נתונים ומטא־דטה|
|Polaris 1.9.1|18181, 18182|REST ובריאות, PostgreSQL 17.7 פנימי|
|Doris 4.1.5|18080, 19030|HTTP ו־MySQL|
|Cube 1.8.39|14001, 15432|REST ו־SQL|
|Superset 6.1.0|18088|לוח הדירוג ומדדי שירות מצרפיים|
|Gradio, Ollama|7863, 11434|צ׳אט ושרת מודל מקומי|

הרשת היא ברירת המחדל המבודדת של Compose. הפורטים קשורים ל־loopback. יישומים מקומיים מהימנים בלבד. Kafka הוא broker יחיד ללא הרשאות רשת נפרדות. תפקידי Polaris מוגבלים לקטלוג המעבדה, בעוד זהויות Doris מוגבלות לטבלאות. הסודות לתשתית נוצרים בזמן ההקמה. אין להעלות לוגים גולמיים. מסדי הקטלוג, קובצי MinIO, יומן Kafka, מצב Flink, נתוני FE ו־BE ולוח Superset נשמרים ב־volumes נפרדים.

## חוזים ושחזור

[חוזה התוצאות](result.schema.json) מסרב לשדות לא מוכרים. demo מייבא רק תצלום שנבדק מול היסטוריה נפרדת של אותה הדגמה. העמודה submission_commit בדוגמה מתייחסת ל־commit המקור של הראיות ששימשו להכנתה. ליצירת ייצוא נפרד מהתג הסופי הריצו `python exchange.py` בעותק עבודה נפרד לאחר checkout. אי אפשר לכלול בקובץ הנחתם את מזהה ה־commit שמכיל אותו עצמו. הייבוא המקומי מבצע שתי קליטות ל־SQLite ארעי לבדיקת מניעת כפילויות, ומשדר רק לעותק הדגמה ב־Kafka. טבלת זכאות חדשה כוללת גם שלוש קבוצות שלא הוגשו. המדדים מחושבים ב־Cube. אין שידור לליגה חיצונית. דוגמת הייבוא מתייחסת לחבילת הדגמה רשומה בלבד.

לבדיקת שרידות העובד השתמשו בתרחיש המובנה. לעצירת כל הפרויקט שמרו נקודת חזרה ורשמו את הנתיב שמוחזר. חזרת worker אוטומטית נבדקה בנפרד מהפעלה של JobManager חדש.

```sh
docker compose exec -T jobmanager flink list
docker compose exec -T jobmanager flink stop -p file:///opt/flink/var/savepoints JOB_ID
docker compose stop
# Resume only services with existing state
docker compose start postgres minio kafka polaris doris jobmanager taskmanager cube superset
sh compile.sh
docker compose exec -T jobmanager flink run -d -s SAVEPOINT_PATH -c League /tmp/league.jar
```

לעצירה ללא מחיקת נתונים השתמשו ב־docker compose stop. מחיקת volumes היא פעולה הרסנית נפרדת לפרויקט זה בלבד באמצעות `docker compose down --volumes`, רק כשאין צורך בנתונים. שמרו בנפרד את הסודות המקומיים הדרושים לשחזור.

להדגמה בת עשר דקות הציגו דקה של ארכיטקטורה, שתי דקות למעקב אחר האירוע, שתיים לנוסחה, שתיים להשוואת המנהלים, שתיים ללוח המשתנה ודקה לראיות ולתג. היעזרו במחברות הקריאה המצורפות. שמרו את הריצה המלאה מראש.

להרצת מחברות הבדיקה עם ליבות Jupyter נפרדות אפשר להריץ `.venv/bin/python check_notebooks.py`. התא האחרון במחברת 02 קורא ל־Ollama המקומי בלבד. חוזה הקלט הוא [event.schema.json](event.schema.json). בקרת ההרשאות של היישום מתווספת לבדיקת המבנה. את בדיקות הקבלה יש להריץ בסיום תרחיש הדגמה מלא. לפני ריצה חדשה אפשר לבדוק את הראיות השמורות באמצעות `.venv/bin/python acceptance.py`.

## תחומי ההגשה

עץ התג assignment-3 מייצג את מטלה 3. בתג assignment-4 נכללות גם תשתית הבסיס ותיקיית Bank4. לא נמצאה היסטוריית Git מקומית של מטלות 1 ו־2 ולכן לא נוצרו עבורן תגיות משוערות. הרשאות גישה למאגר הפרטי הן באחריות בעלי המאגר.

## בדיקת OpenAI בענף bank3-openai

התג המקורי `assignment-3` נשמר. להרצת הגרסה שבארכיון אין צורך לעבור לתג המקורי. לאחר הקמת השירותים וטעינת נתוני ההדגמה, ודאו שקיימת יתרת קרדיטים מאושרת בארגון שאליו משויך המפתח. אין בקוד בדיקת יתרה. כל קריאה חיצונית עשויה לצרוך קרדיטים.

שמרו את `OPENAI_API_KEY` בסביבת הריצה הפרטית בלבד. אחרי אימות הזכאות אפשר לבצע את הבדיקה מהשורש.

```sh
ENABLE_OPENAI=1 OPENAI_MODEL=gpt-4.1-mini .venv/bin/python openai_demo.py --live
```

הבדיקה שולחת שבע שאלות סינתטיות לבחירת כלי בלבד. חמש שאלות של M101 ואותה שאלה במקביל לשני מנהלים. בקשת גישה לסניף אחר נבדקת מקומית. בחירת הדוח מוגבלת למגשים המורשים. הרשומות נשארות בשרת המקומי. רק לאחר הצלחה מלאה נכתב `proof/openai_live.json`. לשימוש אינטראקטיבי הפעילו `PROVIDER=openai ENABLE_OPENAI=1 OPENAI_MODEL=gpt-4.1-mini .venv/bin/python app.py` עם מפתח פרטי. כל שאלה מורשית במצב זה נשלחת לספק. ברירת המחדל היא Ollama.

תוצאות הריצה נמצאות ב־[openai_live.json](proof/openai_live.json) וב־[openai_ui.json](proof/openai_ui.json). לבדיקת הראיות ללא קריאה נוספת הריצו `.venv/bin/python -m pytest -q test_openai_evidence.py` לפני הפעלת תרחיש חדש. לשחזור הבדיקה האינטראקטיבית הפעילו את שרת Gradio במצב החיצוני כמתואר לעיל ואז הריצו במסוף נפרד `.venv/bin/python openai_ui_check.py --live`. נדרשת שאלה חיצונית אחת נוספת. אל תכניסו מפתחות לקבצי ההגשה.
