import os
from datetime import date
from django.utils import timezone

MODEL_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(MODEL_DIR, 'nutrition_model.pkl')

_cached_model = None

def get_model():
    global _cached_model
    if _cached_model is None:
        import joblib  # lazy — only loaded on first prediction
        if not os.path.exists(MODEL_PATH):
            # Train model if not present
            from MyNewApp.ml.train_nutrition_model import train_and_save
            train_and_save()
        _cached_model = joblib.load(MODEL_PATH)
    return _cached_model

def calculate_age_months(date_of_birth):
    today = timezone.localdate()
    months = (today.year - date_of_birth.year) * 12 + (today.month - date_of_birth.month)
    if today.day < date_of_birth.day:
        months -= 1
    return max(1, months)

from MyNewApp.ml.who_zscore import classify_who_zscores, compute_child_zscores


def predict_nutritional_status(date_of_birth, gender_str, weight_kg, height_cm):
    """
    Predicts nutritional status using the WHO-CGS trained Random Forest model,
    enriched with official WHO LMS Z-scores (WAZ, HAZ, WHZ, BAZ).

    Returns:
        dict: {
            'status': 'Normal' | 'Underweight' | 'Severely Underweight' | 'Overweight',
            'bmi': float,
            'age_months': int,
            'waz': float or None,
            'haz': float or None,
            'whz': float or None,
            'is_at_risk': bool,
            'flag_type': str or None,
            'recommendation': str
        }
    """
    if not weight_kg or not height_cm or float(height_cm) <= 0:
        return {
            'status': 'Unassessed',
            'bmi': None,
            'age_months': calculate_age_months(date_of_birth) if date_of_birth else None,
            'waz': None,
            'haz': None,
            'whz': None,
            'is_at_risk': False,
            'flag_type': None,
            'recommendation': 'Weight and height required for assessment.'
        }

    weight = float(weight_kg)
    height = float(height_cm)
    height_m = height / 100.0
    bmi = round(weight / (height_m ** 2), 2)
    age_months = calculate_age_months(date_of_birth) if isinstance(date_of_birth, (date,)) else 36
    gender_num = 1 if str(gender_str).lower().startswith('f') else 0
    zscores = compute_child_zscores(age_months, gender_num, height, weight)

    try:
        import pandas as pd  # lazy — only loaded on first prediction
        model = get_model()
        input_df = pd.DataFrame([{
            'age_months': age_months,
            'gender': gender_num,
            'height_cm': height,
            'weight_kg': weight,
            'bmi': bmi
        }])
        status = model.predict(input_df)[0]
    except Exception:
        # Exact WHO-CGS LMS Z-score fallback
        status = classify_who_zscores(zscores['waz'], zscores['whz'], zscores['baz'])

    # Determine risk & recommendation
    is_at_risk = status in ['Underweight', 'Severely Underweight', 'Overweight']
    flag_type = 'Underweight' if 'Underweight' in status else None
    waz_note = f" (WHO WAZ: {zscores['waz']})" if zscores['waz'] is not None else ""

    if status == 'Severely Underweight':
        rec = f"Urgent: Child requires immediate supplementary feeding, therapeutic care, and pediatric checkup{waz_note}."
    elif status == 'Underweight':
        rec = f"Child is underweight. Recommended for CDC daily dietary supplementation and monthly monitoring{waz_note}."
    elif status == 'Overweight':
        rec = f"Child is overweight. Advise parents on balanced meals and active physical play{waz_note}."
    else:
        rec = f"Normal growth parameters. Continue healthy diet and regular development tracking{waz_note}."

    return {
        'status': status,
        'bmi': bmi,
        'age_months': age_months,
        'waz': zscores['waz'],
        'haz': zscores['haz'],
        'whz': zscores['whz'],
        'is_at_risk': is_at_risk,
        'flag_type': flag_type,
        'recommendation': rec
    }
