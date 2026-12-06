"""
Official WHO Child Growth Standards (0-60 months) LMS Z-score calculator.

Reference data: WorldHealthOrganization/anthro (`data-raw/growthstandards/`):
  - weianthro.txt : Weight-for-Age (0-1856 days)
  - lenanthro.txt : Length/Height-for-Age (0-1856 days)
  - bmianthro.txt : BMI-for-Age (0-1856 days)
  - wflanthro.txt : Weight-for-Length (45.0-110.0 cm)
  - wfhanthro.txt : Weight-for-Height (65.0-120.0 cm)
"""

import csv
import math
import os

_STANDARDS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'who_standards')
_TABLES = None

DAYS_PER_MONTH = 30.4375
MAX_WHO_DAYS = 1856


def _load_lms_table(filename, key_col):
    """Load a tab-delimited WHO LMS file into {(sex, key): (l, m, s)}."""
    path = os.path.join(_STANDARDS_DIR, filename)
    table = {}
    with open(path, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f, delimiter='\t')
        for row in reader:
            sex = int(row['sex'])
            key = round(float(row[key_col]), 1) if key_col in ('height', 'length') else int(row[key_col])
            table[(sex, key)] = (float(row['l']), float(row['m']), float(row['s']))
    return table


def get_who_tables():
    """Lazy-load and cache official WHO LMS reference tables."""
    global _TABLES
    if _TABLES is None:
        _TABLES = {
            'wfa': _load_lms_table('weianthro.txt', 'age'),
            'hfa': _load_lms_table('lenanthro.txt', 'age'),
            'bfa': _load_lms_table('bmianthro.txt', 'age'),
            'wfl': _load_lms_table('wflanthro.txt', 'length'),
            'wfh': _load_lms_table('wfhanthro.txt', 'height'),
        }
    return _TABLES


def compute_who_zscore(y, l, m, s):
    """Compute WHO-adjusted Box-Cox LMS Z-score (WHO Child Growth Standards, Ch. 7)."""
    if y <= 0 or m <= 0 or s <= 0:
        return None
    if abs(l) < 1e-9:
        z = math.log(y / m) / s
    else:
        z = ((y / m) ** l - 1.0) / (s * l)

    if z > 3.0 and abs(l) >= 1e-9:
        sd3pos = m * ((1.0 + l * s * 3.0) ** (1.0 / l))
        sd2pos = m * ((1.0 + l * s * 2.0) ** (1.0 / l))
        z = 3.0 + (y - sd3pos) / (sd3pos - sd2pos)
    elif z < -3.0 and abs(l) >= 1e-9:
        sd3neg = m * ((1.0 + l * s * (-3.0)) ** (1.0 / l))
        sd2neg = m * ((1.0 + l * s * (-2.0)) ** (1.0 / l))
        z = -3.0 + (y - sd3neg) / (sd2neg - sd3neg)

    return round(z, 2)


def inverse_lms(z, l, m, s):
    """Return measurement y corresponding to a given Z-score and WHO (l, m, s)."""
    if abs(l) < 1e-9:
        return m * math.exp(s * z)
    inner = 1.0 + l * s * z
    if inner <= 0.05:
        inner = 0.05
    return m * (inner ** (1.0 / l))


def compute_child_zscores(age_months, gender_num, height_cm, weight_kg):
    """
    Compute WAZ, HAZ, WHZ, and BAZ using official WHO-CGS LMS tables.
    `gender_num`: 0 = Male (WHO sex=1), 1 = Female (WHO sex=2).
    """
    tables = get_who_tables()
    who_sex = 2 if int(gender_num) == 1 else 1
    age_days = max(0, min(MAX_WHO_DAYS, int(round(float(age_months) * DAYS_PER_MONTH))))
    height_key = round(float(height_cm), 1)
    bmi = float(weight_kg) / ((float(height_cm) / 100.0) ** 2)

    l_w, m_w, s_w = tables['wfa'][(who_sex, age_days)]
    l_h, m_h, s_h = tables['hfa'][(who_sex, age_days)]
    l_b, m_b, s_b = tables['bfa'][(who_sex, age_days)]

    waz = compute_who_zscore(float(weight_kg), l_w, m_w, s_w)
    haz = compute_who_zscore(float(height_cm), l_h, m_h, s_h)
    baz = compute_who_zscore(bmi, l_b, m_b, s_b)

    whz = None
    if age_days <= 730 and (who_sex, height_key) in tables['wfl']:
        l_wh, m_wh, s_wh = tables['wfl'][(who_sex, height_key)]
        whz = compute_who_zscore(float(weight_kg), l_wh, m_wh, s_wh)
    elif (who_sex, height_key) in tables['wfh']:
        l_wh, m_wh, s_wh = tables['wfh'][(who_sex, height_key)]
        whz = compute_who_zscore(float(weight_kg), l_wh, m_wh, s_wh)

    return {'waz': waz, 'haz': haz, 'whz': whz, 'baz': baz}


def classify_who_zscores(waz, whz=None, baz=None):
    """
    Classify nutritional status following WHO-CGS / Philippine NNC OPT Plus cutoffs:
      - WAZ < -3 SD  -> Severely Underweight
      - WAZ < -2 SD  -> Underweight
      - WHZ > +2 SD (or BAZ > +2 SD when height is outside WFH table) -> Overweight
      - Otherwise    -> Normal
    """
    if waz is not None:
        if waz < -3.0:
            return 'Severely Underweight'
        if waz < -2.0:
            return 'Underweight'
    ref_overweight = whz if whz is not None else baz
    if ref_overweight is not None and ref_overweight > 2.0:
        return 'Overweight'
    return 'Normal'
