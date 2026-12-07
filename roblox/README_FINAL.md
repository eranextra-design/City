# העיר ברובלוקס: התקנה נקייה מההתחלה

בחבילה יש רק מה שצריך:

| קובץ | מה זה |
|---|---|
| תיקייה `1_import` | 6 קבצים לייבוא: `City_1` עד `City_4`, `Clouds`, `Life` |
| `2_CitySetup.lua` | סקריפט אחד שמסדר הכל (להריץ פעם אחת ב-Command Bar) |
| `3_CityLife.lua` | הסקריפט שמזיז את הדמויות והמכוניות |

אפשר למחוק את כל הקבצים הישנים שהורדת קודם. רק החבילה הזאת נחוצה.

## השלבים

1. ב-Roblox Studio: **File > New**, ובוחרים **Baseplate**. (מקום חדש לגמרי, לא את battle city.)
2. **Home > Import 3D**, ובוחרים את כל 6 הקבצים מתוך התיקייה `1_import` (אפשר לסמן את כולם יחד).
   בחלון ההגדרות: **Anchored** דלוק, **Scale Unit** = **Studs**. לוחצים **Import**. לא משנה איפה הם נוחתים.
3. מוודאים שהמשחק **לא** רץ (אין כפתור Stop אדום פעיל).
4. **View > Output** (חלון התוצאות) ו-**View > Command Bar**.
5. פותחים את `2_CitySetup.lua`, מעתיקים את **כל** התוכן, מדביקים ב-Command Bar ולוחצים **Enter**.
   Studio עלול להיתקע דקה או שתיים. ב-Output צריכה להופיע שורה שמתחילה ב-`CitySetup final done` עם שני מספרים זהים.
6. ב-Explorer: **StarterPlayer > StarterPlayerScripts**, לוחצים על הפלוס ובוחרים **LocalScript**.
   מוחקים מה שכתוב בו ומדביקים את **כל** התוכן של `3_CityLife.lua`.
7. **Play**. ב-Output צריך להופיע `CityLife: 24 of 24 moving things are in the city.`
8. **File > Save to Roblox**.

## אם משהו לא נראה טוב

מצלמים את חלון ה-Output ואת המקום הבעייתי, ושולחים.
